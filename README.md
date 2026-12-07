# WhisperLink

Near-ultrasonic acoustic data transfer over standard PC speakers and microphones.

Uses continuous-phase 8-FSK in the 18.0–20.1 kHz band (inaudible to most adults, within standard 48 kHz audio hardware limits), linear chirp synchronization, Reed-Solomon error correction, optional zlib compression, and AES-256-GCM encryption.

## Install

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e .
```

## Quick Start (Windows)

- **GUI (recommended):** Double-click `whisperlink.bat` (auto-installs `.venv` on first run and uses signed `pythonw.exe`).
- **Standalone ZIP:** Download `WhisperLink-win64.zip` from [Releases](https://github.com/sayborok/WhisperLink/releases), extract, and run `whisperlink.exe`.
- **CLI launchers:** Double-click `receiver.bat` or `sender.bat`.

## Usage

Check how well your speaker and microphone respond in the 17.5–20.5 kHz range:

```bash
fantooth calibrate
```

Listen on the receiving machine:

```bash
fantooth listen
```

Send a message:

```bash
fantooth send "hello world"
```

Send an encrypted message:

```bash
fantooth --key mysecret send "confidential"
fantooth --key mysecret listen
```

Send a file in chunks:

```bash
fantooth send-file notes.txt
fantooth listen --out-dir ./received
```

Run an in-memory self-test without audio hardware:

```bash
fantooth loopback "test 123"
```

## Options

- `--tones {2,4,8}` — M-FSK tone count (default: `8`)
- `--base-freq` — lowest tone frequency in Hz (default: `18000`)
- `--freq-step` — spacing between tones in Hz (default: `300`)
- `--symbol-ms` — duration of each symbol in ms (default: `35`)
- `--volume` — output amplitude between `0.0` and `1.0` (default: `0.5`)
- `--key` — passphrase for AES-256-GCM encryption
- `--no-compress` — disable automatic zlib compression

## Protocol

```text
[ Chirp 17.8-20.3 kHz ] [ Guard 10ms ] [ Header (5B) + RS(4B) ] [ Body + CRC-8 + RS(8B) ]
```

- **Chirp sync:** Matched-filter cross-correlation locates frame start to sample accuracy.
- **8-FSK modulation:** 3 bits per symbol with continuous phase and smoothed transitions to prevent audible clicks.
- **Error correction:** Reed-Solomon FEC recovers corrupted bytes automatically, backed by a CRC-8 check.
- **Vectorized demodulation:** 4th-order Butterworth bandpass filter (`17.4–20.7 kHz`) + matrix DFT tone detection.
