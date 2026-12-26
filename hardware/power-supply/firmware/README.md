# ATtiny84A power-monitor firmware

`power_monitor.c` is the reference firmware for the 5 V ATtiny84A-PU in the schematic. It is written for avr-gcc/avr-libc, not for the Arduino framework.

## Build (verified)

The delivered files were compiled with AVR GCC 16.1.0 using:

```text
avr-gcc -mmcu=attiny84a -DF_CPU=8000000UL -Os -std=gnu11 -Wall -Wextra \
  -ffunction-sections -fdata-sections -Wl,--gc-sections \
  power_monitor.c -o power_monitor.elf
avr-objcopy -O ihex -R .eeprom power_monitor.elf power_monitor.hex
avr-size power_monitor.elf
```

Result: exit 0, no compiler warnings; `text 1446, data 0, bss 1` bytes in the delivered build. The ELF/HEX are for an ATtiny84A with a nominal 8 MHz internal RC and 5 V supply. Check fuse settings with your programmer; the code clears CKDIV8 at runtime so no external crystal is needed. The compiled firmware has **not been flashed or exercised on hardware**.

## Behaviour

- On reset/power-up the indicators show the actual TPS2121 selection: green D_CAR for car/IN1, amber D_PT for PowerTank/IN2.
- ST changes (PB2 pin-change interrupt) wake the MCU and update the LEDs.
- Pressing KEY (PA3 to GND) measures PT_OK through the 1.8 M / 390 k divider on ADC1, releases U3 from power-down, turns on the TM1637 module supply through Q5/PA7, and shows a voltage-based percentage estimate for about 8 seconds.
- Display reads `P 78` for ≈78%, `P100` for 100%, and `----` if PT7 voltage is below 9 V (absent, off, or CHA selected).
- After the timeout the firmware sends the TM1637 display-off command, turns off Q5, disables the display pins and returns to `SLEEP_MODE_PWR_DOWN`. LEDs remain latched. ADC is disabled before sleep.
- The gauge is a coarse OCV estimate only; it does not coulomb-count and does not disconnect the battery. See the main README for the table and limitations.

## Hardware assumptions

- TM1637 4-digit module powered from +5V_DISP, with its own pull-ups on CLK/DIO (most modules have them). Clock=PA4, DIO=PA5.
- Display map is the common `0xC0` left-to-right, LSB-first TM1637 module. Some inexpensive modules differ; adjust `display_pct` / digit order if yours does.
- LED cathodes connect to PA2 and PB1; 15 k pulls to +5 V through the LEDs. Both active low.
- Q5 AO3401 is a P-channel high-side switch. PA7 low turns it on. Do not omit R_DISP_PU (100 kΩ source-to-gate): it is the power-off pull-up.

## If you do not need the meter

The power path (F1/F2, D3/D4, Q1/Q2, U1, U2, L1 and their passives) runs without this firmware or the monitor parts. You may omit the whole monitor for a pure hardware build and rely on PowerTank's built-in green/yellow indicator. If U3 is omitted, keep R_ST as the TPS2121 ST pull-up or leave ST grounded as permitted by TI; do not leave a floating wire stub.
