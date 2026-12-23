# TODO — pendientes con el teclado físico

Notas para retomar cuando el K552W-KR (`258a:002a`) esté a mano.
Contexto y fuentes: [`RESEARCH-2026-12-23.md`](RESEARCH-2026-12-23.md) · [`PROTOCOL.md`](PROTOCOL.md) §11.

## 1. Confirmar cuál mapa de report 10 es el real (BYK901 vs legacy)

Todo se restaura con el hex impreso por cada comando (`writecfg`). Empezar en solo lectura:

```bash
python k552.py info > before.txt        # guardar config actual
python k552.py byk-info                 # imprime legacy EV2 y BYK901 lado a lado
```

- [ ] **¿Brillo en byte 4 o byte 2?**
  `python k552.py byk-light --brightness 5` → si cambia el brillo, el mapa BYK901 es el
  correcto. Luego `python k552.py byk-light --brightness 0` (debe apagar).
  Alternativa: `python k552.py brightness 4` (legacy, byte 2).
- [ ] **¿Velocidad en byte 3?** `python k552.py byk-light --speed 1` vs `--speed 5`
  (tabla BYK901: slider 1..5 → raw 5..1).
- [ ] **¿Byte 2 es grupo de color 1..15?** `byk-light --group 1..15` en un modo con color.
- [ ] Anotar resultado y actualizar `PROTOCOL.md` §2:
      si BYK901 gana → cambiar mapa por defecto en `k552.py`/`app/` o añadir selector de perfil;
      si gana el legacy → dejar §11 como hipótesis descartada para esta revisión.

## 2. Probar la máscara de grupo de report 11 (posible per-key sin flashear)

```bash
python k552.py byk-light --mode 4 --group 9
python k552.py byk-game 9 esc w a s d up left down right
```

- [ ] ¿Se encienden **solo** Esc, W, A, S, D y flechas? (grupo 0 por defecto de dragonize).
- [ ] Probar `byk-game 9 a b c` y `byk-game 10 a b c` (grupos 10–15 = `paint_groups 0x7f00`).
- [ ] Si funciona: añadir selector de perfil BYK901 al app Electron (modos 1–9 con sus
      nombres, grupo 1–15, brillo 0–5, editor de máscara por grupo; el preview actual
      se adapta) y documentar el protocolo verificado.
- [ ] Restaurar: `python k552.py writecfg <hex de before.txt>`.

## 3. SMK firmware v2 + layout KR (solo si se quiere RGB por tecla completo)

Fuente: <https://github.com/Scrollog/redragon-k552-smk-firmware> (`docs/keyboards/redragon-k552.md`,
`redragon-k552-app.md`) y app <https://github.com/Scrollog/redragon-k552-smk-app>.

- [ ] **Antes de nada:** backup completo verificado del stock
      (`sinodude read -c sinodude-serial -p sh68f90a --port COM5 backup.hex`, leer 3+ veces
      y comparar; el lector puede fallar 5–35 bytes por lectura). Guardar fuera del repo.
- [ ] Confirmar en la placa del K552W-KR que pines de filas/columnas coinciden con el doc
      ABNT2 (filas P7.0–P7.3, P5.3, P5.4; columnas P5.0–P5.2, P3.5–P3.0, P2.5–P2.0, P1.5/P1.4).
- [ ] Exportar keymap actual: `python k552.py keymap > keymap-before.txt`.
- [ ] Crear layout KR en `src/keyboards/redragon-k552/layouts/` (o fork) usando ese keymap;
      no flashear el layout ABNT2 (Ç/ñ) en el teclado KR.
- [ ] Compilar con SDCC (ver `tools/build_windows.py` / Meson) y flashear con
      `sinodude write ... --customer_option "A4E063C00F000088"`.
- [ ] Probar teclado completo (todas las teclas, ghosting/rollover), luces de bloqueo y
      app Windows (efectos, colores por tecla, capas, macros).
- [ ] Si va bien: documentar en README/protocolo y añadir enlace al `.hex` o instrucciones.

## 4. Pendientes menores

- [ ] `report 12` (macros BYK901): formato de registro de 3 bytes documentado en
      `RESEARCH-2026-12-23.md`; añadir comando si se confirma que el stock lo acepta.
- [ ] Report 5 / COL03: sin uso conocido en nuestro descriptor; no tocar sin evidencia.

## Estado

- [x] Investigación externa hecha y commiteada (`5037d70`: `RESEARCH-2026-12-23.md`,
      `PROTOCOL.md` §11, helpers BYK901 en `k552.py` y `app/protocol.js`, tests 14+9).
- [ ] Pruebas de hardware pendientes (sin teclado hasta volver).
