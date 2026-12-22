# Monitor inputs (DDC/CI)

In the editor, add a button with the **Computer → Switch monitor input** action. Select an external monitor and its input. Only monitors that answer the DDC/CI input-source query are listed. DDC/CI must be enabled in the monitor's on-screen menu. HDMI-CEC is unrelated.

Windows uses the native DXVA2 monitor configuration API (no additional software). Linux uses the same optional `ddcutil` installation and I²C permissions as external-display brightness; no automatic installation or elevated command runs. On Apple Silicon, the existing DDC transport supports an experimental single external display; Intel Macs and multiple external displays are not supported by this first implementation. Some docks, adapters or ports do not forward DDC/CI.

When the monitor reports its inputs, DashHub uses those codes. Otherwise, HDMI 1/2 and DisplayPort 1/2 are suggestions, not a guarantee. A manual decimal or hexadecimal code can be used if the monitor does not report a list. USB-C codes are model-specific. Keep the physical monitor controls available: switching inputs may disconnect the DDC/CI channel, so the computer you switched away from might not be able to switch back. DashHub sends a single command and does not claim that a successful driver response proves the image changed.

This action runs on the PC with the monitor physically attached, not on DashHub Server itself.
