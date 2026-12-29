# LocalReel tests

Run from the repository root: python -m unittest discover -s tests -v.

Integration tests generate temporary synthetic media using FFmpeg. They skip when FFmpeg is unavailable; no private photos or audio are used.
