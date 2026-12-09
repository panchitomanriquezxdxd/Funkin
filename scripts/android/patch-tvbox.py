#!/usr/bin/env python3
"""
Adapts the pinned lime and openfl libraries to run on low-end Android TV boxes,
such as the Rockchip RK3528 (Mali-450 GPU: OpenGL ES 2.0, 4096px textures).

Run it from the project root, after `hmm install` and before `lime rebuild android`:

    python3 scripts/android/patch-tvbox.py

It is safe to run more than once. It fails loudly if a library no longer
contains the code it expects (for example after updating hmm.json).
"""

import subprocess
import sys
from pathlib import Path


def lib_root(name):
    """Find the folder of a haxelib, using the repository haxelib points at."""
    repo = subprocess.check_output(["haxelib", "config"], text=True).strip()
    root = Path(repo) / name / "git"
    if not root.is_dir():
        sys.exit(f"error: {name} not found at {root}. Did you run `hmm install`?")
    return root


def patch(path, old, new):
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    if new in text:
        print(f"already patched: {path}")
        return
    if text.count(old) != 1:
        sys.exit(f"error: expected exactly one match in {path} for:\n{old}")
    path.write_text(text.replace(old, new), encoding="utf-8")
    print(f"patched: {path}")


def main():
    lime = lib_root("lime")
    openfl = lib_root("openfl")
    template = lime / "templates/android/template/app/src/main"

    # 1. Fall back to OpenGL ES 2.0 when an ES 3.0 window/context can't be created.
    patch(
        lime / "project/src/backend/sdl/SDLWindow.cpp",
        """		sdlWindow = SDL_CreateWindow(title, width, height, sdlWindowFlags);

		if (!sdlWindow)
""",
        """		sdlWindow = SDL_CreateWindow(title, width, height, sdlWindowFlags);

#ifdef __ANDROID__
		// GPUs such as the Mali-450 only support OpenGL ES 2.0.
		context = sdlWindow ? SDL_GL_CreateContext(sdlWindow) : 0;

		if (!context)
		{
			if (sdlWindow)
			{
				SDL_DestroyWindow(sdlWindow);
			}

			SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 2);
			sdlWindow = SDL_CreateWindow(title, width, height, sdlWindowFlags);
		}
#endif

		if (!sdlWindow)
""",
    )
    patch(
        lime / "project/src/backend/sdl/SDLWindow.cpp",
        """		context = SDL_GL_CreateContext(sdlWindow);

		if (context && SDL_GL_MakeCurrent(sdlWindow, context))
""",
        """		if (!context)
		{
			context = SDL_GL_CreateContext(sdlWindow);
		}

		if (context && SDL_GL_MakeCurrent(sdlWindow, context))
""",
    )

    # 2. Manifest: allow ES 2.0 and show the game on the Android TV home screen.
    manifest = template / "AndroidManifest.xml"
    patch(
        manifest,
        '<uses-feature android:glEsVersion="0x00030000" android:required="true" />',
        '<uses-feature android:glEsVersion="0x00020000" android:required="true" />\n'
        '\t<uses-feature android:name="android.software.leanback" android:required="false" />',
    )
    patch(
        manifest,
        '<category android:name="android.intent.category.LAUNCHER" />\n',
        '<category android:name="android.intent.category.LAUNCHER" />\n'
        '\t\t\t\t<category android:name="android.intent.category.LEANBACK_LAUNCHER" />\n',
    )
    patch(manifest, "<application ::foreach", '<application android:banner="@mipmap/ic_launcher" ::foreach')

    # 3. Treat TV remotes as keyboards, not gamepads. As a gamepad, the remote's
    #    Back button would be Select, which restarts the song.
    patch(
        template / "java/org/libsdl/app/SDLControllerManager.java",
        """                ((sources & InputDevice.SOURCE_DPAD) == InputDevice.SOURCE_DPAD) ||
""",
        """                // D-pad only devices (TV remotes) are handled as keyboards.
""",
    )

    # 4. Downscale textures larger than the GPU limit when uploading them.
    #    The BitmapData keeps its logical size, so atlas coordinates still work.
    bitmap_data = openfl / "src/openfl/display/BitmapData.hx"
    patch(
        bitmap_data,
        """			__textureContext = context.__context;
			__texture = context.createRectangleTexture(width, height, BGRA, false);
""",
        """			__textureContext = context.__context;
			var allocWidth = width;
			var allocHeight = height;
			#if android
			var maxSize:Int = context.gl.getParameter(context.gl.MAX_TEXTURE_SIZE);
			if (image != null && maxSize > 0 && (width > maxSize || height > maxSize))
			{
				var ratio = maxSize / Math.max(width, height);
				allocWidth = Std.int(Math.max(1, Std.int(width * ratio)));
				allocHeight = Std.int(Math.max(1, Std.int(height * ratio)));
			}
			#end
			__texture = context.createRectangleTexture(allocWidth, allocHeight, BGRA, false);
""",
    )
    patch(
        bitmap_data,
        """			var textureImage = image;

			#if (js && html5)
""",
        """			var textureImage = image;

			#if android
			@:privateAccess
			if (textureImage.buffer.width > __texture.__width || textureImage.buffer.height > __texture.__height)
			{
				textureImage = textureImage.clone();
				textureImage.resize(__texture.__width, __texture.__height);
				textureImage.version = image.version;
			}
			#end

			#if (js && html5)
""",
    )
    patch(
        bitmap_data,
        """			__textureWidth = textureImage.buffer.width;
			__textureHeight = textureImage.buffer.height;
""",
        """			__textureWidth = #if android image.buffer.width #else textureImage.buffer.width #end;
			__textureHeight = #if android image.buffer.height #else textureImage.buffer.height #end;
""",
    )

    # 5. Optional (-Dtvbox_16bit): upload textures as RGBA4444. Unlike ASTC, every
    #    GLES 2.0 GPU supports it. It halves video memory and bandwidth, at the cost
    #    of some color banding in gradients.
    patch(
        openfl / "src/openfl/display3D/textures/TextureBase.hx",
        """		#else
		__uploadTexture2D(__textureTarget, image.buffer.width, image.buffer.height, internalFormat, format, image.data);
		#end

		__context.__bindGLTexture2D(null);
""",
        """		#else
		#if (android && tvbox_16bit)
		if (internalFormat != gl.ALPHA && image.buffer.bitsPerPixel == 32)
		{
			var w = image.buffer.width;
			var h = image.buffer.height;
			var src = image.data;
			var out = new lime.utils.UInt16Array(w * h);
			var bgra = image.buffer.format == lime.graphics.PixelFormat.BGRA32;
			var ri = bgra ? 2 : 0;
			var bi = bgra ? 0 : 2;
			var o = 0;
			for (i in 0...w * h)
			{
				var r = Std.int((src[o + ri] * 15 + 127) / 255);
				var g = Std.int((src[o + 1] * 15 + 127) / 255);
				var b = Std.int((src[o + bi] * 15 + 127) / 255);
				var a = Std.int((src[o + 3] * 15 + 127) / 255);
				out[i] = (r << 12) | (g << 8) | (b << 4) | a;
				o += 4;
			}
			gl.texImage2D(__textureTarget, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_SHORT_4_4_4_4, out);
			// Force the next upload to reallocate: __uploadTexture2D assumes 8-bit data.
			__memoryWidth = 0;
			__memoryHeight = 0;
		}
		else
		#end
		__uploadTexture2D(__textureTarget, image.buffer.width, image.buffer.height, internalFormat, format, image.data);
		#end

		__context.__bindGLTexture2D(null);
""",
    )


if __name__ == "__main__":
    main()
