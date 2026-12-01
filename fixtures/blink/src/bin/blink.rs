//! Host stand-in for the blink firmware: prints the LED level instead of driving a GPIO.
//!
//! The release-smoke workflow builds, packages and installs this binary, so
//! `release-binaries.yml` and `scripts/install.sh` are exercised without a real release.

use std::convert::Infallible;
use std::time::Duration;

use blink::Blinker;
use embedded_hal::delay::DelayNs;
use embedded_hal::digital::{ErrorType, OutputPin};

struct StdoutLed;

impl ErrorType for StdoutLed {
    type Error = Infallible;
}

impl OutputPin for StdoutLed {
    fn set_high(&mut self) -> Result<(), Infallible> {
        println!("on");
        Ok(())
    }

    fn set_low(&mut self) -> Result<(), Infallible> {
        println!("off");
        Ok(())
    }
}

struct Sleep;

impl DelayNs for Sleep {
    fn delay_ns(&mut self, ns: u32) {
        std::thread::sleep(Duration::from_nanos(ns.into()));
    }
}

fn main() {
    if std::env::args().nth(1).as_deref() == Some("--version") {
        println!("blink {}", env!("CARGO_PKG_VERSION"));
        return;
    }
    let Ok(()) = Blinker::new(StdoutLed, Sleep).blink(3, 100);
}
