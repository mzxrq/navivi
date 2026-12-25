# services/vdoprocessing/clean_audio.py

## FILTER
`highpass` takes the rumble under 80 Hz, `afftdn` lowers what is under -25 dB by up to 20 dB. Measured with brown noise under
speech-like tones: 14 to 16 dB less in the pauses, the words change by 0.04 dB. `afftdn` gives everything back exactly 25 ms late at
any sample rate, so 25 ms are added at the end and cut at the start; without that the last 25 ms are lost too.

## cleaned
The name carries a hash of the recording's content: a replaced file gets a new copy, a copied project keeps its old ones.
FLAC because its length is exact and the app window plays it. Copies of recordings no longer used stay in the folder.
