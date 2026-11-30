
## 2026.03.11 - Initial test suite for segmenter module

Eleven unit tests across four test classes covering all four segmenter functions: combine preserves images and returns correct page offsets; split respects newlines, falls back to spaces, handles short/empty content, returns correct char ranges, and preserves equations; write creates numbered files; and build_segment_to_page_map correctly identifies overlapping pages including single-page segments.
