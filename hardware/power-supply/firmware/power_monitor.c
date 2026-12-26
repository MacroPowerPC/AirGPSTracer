/*
 * Air780EGG power manager / PT7 voltage gauge — ATtiny84A-PU reference firmware
 * Target: 5 V VCC, 8 MHz internal RC (CKDIV8 cleared in clock_init), avr-gcc.
 *
 * Pin map (physical PDIP-14 pin in brackets):
 *   PA0 [13] ADC0  CAR_OK divider          PB0 [2]  unused, input, no pull-up
 *   PA1 [12] ADC1  PT7_OK divider          PB1 [3]  LED_PT_N  active-low amber LED
 *   PA2 [11] LED_CAR_N active-low green    PB2 [5]  ST_CAR from TPS2121 ST
 *   PA3 [10] KEY_N tactile switch to GND   PB3 [4]  RESET, 10 k pull-up on board
 *   PA4 [9]  DISP_CLK / ISP SCK            PA5 [8]  DISP_DIO / ISP MISO
 *   PA6 [7]  ISP MOSI only                 PA7 [6]  DISP_PWR_EN, low = Q5 ON
 *   GND [14], VCC [1]
 *
 * This is reference firmware for the schematic in the parent directory.
 * It was not built or run during the schematic-only delivery. Check fuses and
 * the TM1637 module's wiring/segment map before relying on the readout.
 */
#include <avr/io.h>
#include <avr/interrupt.h>
#include <avr/sleep.h>
#include <avr/wdt.h>
#include <util/delay.h>
#include <stdint.h>
#include <stdbool.h>

#define PA(n) (1u << (n))
#define PB(n) (1u << (n))

#define LED_CAR_BIT PA(2)
#define LED_PT_BIT  PB(1)
#define KEY_BIT     PA(3)
#define DISP_EN_BIT PA(7)
#define ST_BIT      PB(2)
#define DISP_CLK    PA(4)
#define DISP_DIO    PA(5)

#define VREF_MV 4980UL        /* measured/expected TPS62933 output with 52.3 k / 10 k */
#define DIV_NUM 2190UL        /* (Rtop + Rbottom) / Rbottom = (1.8 M + 390 k) / 390 k */
#define PT7_PRESENT_MV 9000UL /* CHA/absent yields ~0 V; treat <9 V as no readout */

static volatile uint8_t wake_flags;
#define WAKE_KEY 1u
#define WAKE_ST  2u

ISR(PCINT0_vect) { wake_flags |= WAKE_KEY; }
ISR(PCINT1_vect) { wake_flags |= WAKE_ST; }

/* The 7-segment glyph for 'P' is 0x73 on common-cathode TM1637 modules. */
static const uint8_t digit_glyph[10] = {
    0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F
};

static void clock_init(void)
{
    CLKPR = _BV(CLKPCE);
    CLKPR = 0;                 /* divide by 1: 8 MHz (only if CKDIV8 fuse set) */
}

static void leds_init_and_update(void)
{
    /* High on the cathode = OFF, low = ON. Keep the chosen state in power-down. */
    DDRB |= LED_PT_BIT;
    DDRA |= LED_CAR_BIT;
    if (PINB & ST_BIT) {       /* ST HIGH => TPS2121 selects IN1/car */
        PORTA &= (uint8_t)~LED_CAR_BIT;
        PORTB |= LED_PT_BIT;
    } else {                   /* ST LOW => IN2/PT7 supplies the load */
        PORTA |= LED_CAR_BIT;
        PORTB &= (uint8_t)~LED_PT_BIT;
    }
}

static void io_init(void)
{
    /* Pull-ups off on all unused / analog pins. */
    PORTA = KEY_BIT | LED_CAR_BIT | DISP_EN_BIT;
    PORTB = LED_PT_BIT;        /* PB2/ST has an external 100 k pull-up; no internal pull-up */
    DDRA = LED_CAR_BIT | DISP_EN_BIT;
    DDRB = LED_PT_BIT;
    leds_init_and_update();
    /* PB2 ST: input, external 100 k pull-up to +5 V; PA3 KEY: input, internal pull-up. */
    PCMSK0 = PA(3);            /* PCINT3 = PA3 = KEY_N */
    PCMSK1 = PB(2);            /* PCINT10 = PB2 = ST_CAR */
    GIMSK |= _BV(PCIE0) | _BV(PCIE1);
}

static void sleep_until_event(void)
{
    set_sleep_mode(SLEEP_MODE_PWR_DOWN);
    cli();
    if (!wake_flags) {
        sleep_enable();
#if defined(BODS) && defined(BODSE)
        sleep_bod_disable();   /* reduces sleep current on ATtiny84A */
#endif
        sei();
        sleep_cpu();
        sleep_disable();
    }
    wake_flags = 0;
    sei();
}

static uint16_t adc_average(uint8_t channel)
{
    ADMUX = channel & 0x1F;    /* single-ended ADC0..ADC7, internal AVcc reference */
    ADCSRA = _BV(ADEN) | _BV(ADPS2) | _BV(ADPS1) | _BV(ADPS0); /* /128 = 62.5 k at 8 MHz */
    (void)ADCL;
    (void)ADCH;
    ADCSRA |= _BV(ADSC);       /* first conversion after enable is discarded */
    while (ADCSRA & _BV(ADSC)) { }
    uint32_t sum = 0;
    for (uint8_t i = 0; i < 64; i++) {
        ADCSRA |= _BV(ADSC);
        while (ADCSRA & _BV(ADSC)) { }
        sum += ADC;
    }
    ADCSRA &= (uint8_t)~_BV(ADEN);
    return (uint16_t)((sum + 32UL) / 64UL);
}

static uint16_t adc_to_mv(uint16_t adc)
{
    /* mV = codes * Vref(mV)/1023 * (Rtop+Rbottom)/Rbottom.
     * Use 64-bit intermediate: the full numerator exceeds 2^32. */
    uint64_t den = 1023ULL * 390ULL;
    uint64_t num = (uint64_t)adc * VREF_MV * DIV_NUM + den / 2ULL;
    return (uint16_t)(num / den);
}

/* Approximate rested / very-light-load OCV curve for a 12 V AGM pack.
 * These points are an engineering estimate, not a PT7-specific datasheet
 * calibration. The result is intentionally a percentage estimate only. */
static uint8_t pt7_soc_estimate(uint16_t mv)
{
    static const uint16_t ocv_mv[] = {11600, 11900, 12200, 12580, 12850};
    static const uint8_t  pct[]    = {   0,    25,    50,    75,   100};
    if (mv <= ocv_mv[0]) return 0;
    if (mv >= ocv_mv[4]) return 100;
    for (uint8_t i = 0; i < 4; i++) {
        if (mv <= ocv_mv[i + 1]) {
            uint16_t span = ocv_mv[i + 1] - ocv_mv[i];
            uint16_t off  = mv - ocv_mv[i];
            uint16_t step = pct[i + 1] - pct[i];
            return (uint8_t)(pct[i] + ((uint32_t)off * step + span / 2) / span);
        }
    }
    return 100;
}

/* ---- TM1637, 4-digit common-cathode LED module at +5V_DISP --------------- */
static void tm_clk_high(void) { PORTA |= DISP_CLK; }
static void tm_clk_low(void)  { PORTA &= (uint8_t)~DISP_CLK; }
static void tm_dio_high(void) { DDRA |= DISP_DIO; PORTA |= DISP_DIO; }
static void tm_dio_low(void)  { DDRA |= DISP_DIO; PORTA &= (uint8_t)~DISP_DIO; }
static void tm_dio_release(void) { DDRA &= (uint8_t)~DISP_DIO; }

static void tm_start(void)
{
    tm_dio_high(); tm_clk_high(); _delay_us(5);
    tm_dio_low(); _delay_us(5);
    tm_clk_low(); _delay_us(5);
}

static void tm_stop(void)
{
    tm_clk_low(); tm_dio_low(); _delay_us(5);
    tm_clk_high(); _delay_us(5);
    tm_dio_high(); _delay_us(5);
}

static void tm_write(uint8_t b)
{
    for (uint8_t i = 0; i < 8; i++) {
        if (b & 1) tm_dio_high(); else tm_dio_low();
        _delay_us(3);
        tm_clk_high(); _delay_us(5);
        tm_clk_low(); _delay_us(3);
        b >>= 1;
    }
    tm_dio_release();          /* ninth clock is ACK; module pull-up/down drives DIO */
    _delay_us(5); tm_clk_high(); _delay_us(5); tm_clk_low(); _delay_us(3);
}

static void display_on_rail(void)
{
    /* Drive CLK/DIO low first, then pull Q5 gate low and allow the rail to settle. */
    PORTA &= (uint8_t)~(DISP_CLK | DISP_DIO);
    DDRA |= DISP_CLK | DISP_DIO;
    PORTA &= (uint8_t)~DISP_EN_BIT;
    _delay_ms(15);
}

static void display_off_rail(void)
{
    tm_start(); tm_write(0x80); tm_stop(); /* display OFF command */
    PORTA |= DISP_EN_BIT;                  /* Q5 OFF */
    PORTA &= (uint8_t)~(DISP_CLK | DISP_DIO);
    DDRA &= (uint8_t)~(DISP_CLK | DISP_DIO);
}

static void display_pct(bool valid, uint8_t pct)
{
    uint8_t d[4];
    if (!valid) {
        d[0] = 0x40; d[1] = 0x40; d[2] = 0x40; d[3] = 0x40; /* ---- */
    } else {
        if (pct > 100) pct = 100;
        d[0] = 0x73;                           /* P = percent-style label */
        d[1] = (pct >= 100) ? digit_glyph[1] : 0x00;
        d[2] = (pct >= 10) ? digit_glyph[(pct / 10) % 10] : 0x00;
        d[3] = digit_glyph[pct % 10];
    }
    tm_start(); tm_write(0x40); tm_stop();    /* auto-increment address */
    tm_start(); tm_write(0xC0);               /* start at first digit */
    for (uint8_t i = 0; i < 4; i++) tm_write(d[i]);
    tm_stop();
    tm_start(); tm_write(0x88 | 0x02); tm_stop(); /* display ON, low brightness */
}

int main(void)
{
    wdt_disable();
    clock_init();
    io_init();
    sei();
    _delay_ms(20);

    for (;;) {
        leds_init_and_update();
        PORTA |= DISP_EN_BIT;                  /* ensure display load is off while idle */
        DDRA &= (uint8_t)~(DISP_CLK | DISP_DIO);

        /* Button wakes the part; a short second look debounces press and release. */
        if (!(PINA & KEY_BIT)) {
            uint16_t car_mv = adc_to_mv(adc_average(0));
            uint16_t pt_mv  = adc_to_mv(adc_average(1));
            (void)car_mv;                      /* available for diagnostics; gauge uses PT7 */
            bool valid = (pt_mv >= PT7_PRESENT_MV);
            uint8_t pct = valid ? pt7_soc_estimate(pt_mv) : 0;
            display_on_rail();
            display_pct(valid, pct);
            for (uint16_t i = 0; i < 800; i++) { /* about 8 s; keep source LEDs live */
                _delay_ms(10);
                leds_init_and_update();
            }
            display_off_rail();
            while (!(PINA & KEY_BIT)) { _delay_ms(5); } /* do not retrigger while held */
            while (PINA & KEY_BIT) { _delay_ms(5); }    /* wait for release */
            _delay_ms(30);
        }
        leds_init_and_update();
        sleep_until_event();
    }
}
