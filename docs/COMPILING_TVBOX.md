# TV box Android (RK3528, 4 GB de RAM)

## Compilar el APK

1. En GitHub, abre la pestaña **Actions** y actívala si es un fork.
2. Ejecuta **Android TV box APK** (también corre al hacer push a `main`).
3. Descarga el artefacto que corresponda a tu equipo:
   - `Funkin-tvbox-armeabi-v7a`: Android de 32 bits (común en TV boxes baratas).
   - `Funkin-tvbox-arm64-v8a`: Android de 64 bits.

Para saber cuál usar: `adb shell getprop ro.product.cpu.abilist`.

## Firma (opcional)

Sin secretos, cada compilación usa una clave temporal y hay que desinstalar antes de actualizar
(se pierde la partida guardada). Para una clave fija, crea los secretos del repositorio
`KEYSTORE_BASE64` (`base64 -w0 mi.keystore`), `KEYSTORE_ALIAS` y `KEYSTORE_PASSWORD`.

## Qué cambia respecto al Android normal

La RK3528 usa una GPU Mali-450: solo OpenGL ES 2.0 y texturas de hasta 4096 px.

- `scripts/android/patch-tvbox.py` parchea lime y openfl: usa OpenGL ES 2.0 si 3.0 no está
  disponible, reduce al subirlas a la GPU las texturas demasiado grandes, trata el control
  remoto como teclado y muestra el juego en el inicio de Android TV.
- Sin texturas ASTC, Newgrounds, anuncios, compras, reseñas ni verificación de edad.
- `-DFEATURE_TV_MODE` oculta los controles táctiles.

## Controles

Se recomienda un gamepad o teclado USB/Bluetooth. Con el control remoto: flechas para moverse y
tocar notas, **OK** para aceptar o pausar y **Atrás** para volver. Muchos remotos no permiten
pulsar dos botones a la vez.

## Limitaciones conocidas

- La Mali-450 es muy limitada. Puede haber bajones de FPS; si pasa, pon la salida de video de
  la TV box en 720p.
- Algunos shaders (por ejemplo la lluvia de Weekend 1) podrían no verse en esta GPU.
- Requiere Android 9 o superior.
