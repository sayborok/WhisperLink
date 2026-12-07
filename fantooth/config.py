import math
from dataclasses import dataclass


@dataclass(frozen=True)
class ModemConfig:
    sample_rate: int = 48000
    base_freq: float = 18000.0
    freq_step: float = 300.0
    tones: int = 8
    symbol_duration: float = 0.035
    chirp_duration: float = 0.06
    chirp_start_freq: float = 17800.0
    chirp_end_freq: float = 20300.0
    guard_duration: float = 0.01
    amplitude: float = 0.5
    fec_nsym: int = 8
    header_fec_nsym: int = 4
    bandpass_low: float = 17400.0
    bandpass_high: float = 20700.0

    def __post_init__(self) -> None:
        if self.tones not in (2, 4, 8):
            raise ValueError("tones must be 2, 4, or 8")

    @property
    def bits_per_symbol(self) -> int:
        return int(math.log2(self.tones))

    @property
    def frequencies(self) -> tuple[float, ...]:
        return tuple(self.base_freq + i * self.freq_step for i in range(self.tones))

    @property
    def samples_per_symbol(self) -> int:
        return int(round(self.sample_rate * self.symbol_duration))

    @property
    def chirp_samples(self) -> int:
        return int(round(self.sample_rate * self.chirp_duration))

    @property
    def guard_samples(self) -> int:
        return int(round(self.sample_rate * self.guard_duration))
