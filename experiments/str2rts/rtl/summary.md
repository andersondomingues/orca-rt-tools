| Run | Mesh | F_CLK (MHz) | Costs of the table | RAM (B) | Simulated (ms) | vsim wall (s) | Iterations | Largest response (ms) | Release offset (cycles) | Largest response from the release of the model (ms) | R_bound (ms) | R_bound above it (%) | D (ms) | Smallest CPU margin of a phase (%) | Packets | Late | Smallest packet slack (cycles) | Jobs after F | Injection violations | Phases conform | Every bound holds |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| APP-80211A (image clock) | 4x4 | 548.640 | max_csv_static | 524288 | 45.0000 | 6996.0 | 24 | 13.4762 | 0 | 13.4762 | 13.9383 | 3.43 | 14.0000 | 5.7 | 680 | 0 | 12370 | 0 | 0 | True | True |
| APP-AUDIOBEAM (table clock) | 4x4 | 690.368 | csv | 65536 | 13.5000 | 2601.6 | 16 | 2.5407 | 0 | 2.5407 | 2.5519 | 0.44 | 3.0000 | 1.3 | 565 | 0 | 15523 | 40 | 119 | True | False |
| APP-AUDIOBEAM (image clock) | 4x4 | 728.544 | max_csv_static | 65536 | 13.5000 | 2504.0 | 16 | 2.5387 | 0 | 2.5387 | 2.5492 | 0.42 | 3.0000 | 4.7 | 565 | 0 | 12158 | 0 | 0 | True | True |
| APP-BEAMFORMER (image clock) | 4x4 | 454.848 | max_csv_static | 65536 | 21.5000 | 2586.5 | 15 | 4.0972 | 0 | 4.0972 | 4.3950 | 7.27 | 5.0000 | 3.0 | 517 | 0 | 12074 | 0 | 0 | True | True |
| APP-BITONIC (image clock) | 4x4 | 570.816 | max_csv_static | 131072 | 37.5000 | 6515.0 | 23 | 12.2459 | 0 | 12.2459 | 12.4408 | 1.59 | 13.0000 | 14.7 | 847 | 0 | 12423 | 0 | 0 | True | True |
| APP-CFAR (table clock) | 2x2 | 412.320 | csv | 65536 | 11.5000 | 304.4 | 14 | 1.5071 | 0 | 1.5071 | 1.5267 | 1.30 | 2.0000 | 4.7 | 48 | 0 | 13707 | 0 | 0 | True | True |
| APP-CFAR (image clock) | 2x2 | 409.856 | max_csv_static | 65536 | 11.5000 | 369.5 | 14 | 1.5073 | 0 | 1.5073 | 1.5269 | 1.30 | 2.0000 | 4.7 | 48 | 0 | 12475 | 0 | 0 | True | True |
| APP-CFIR (table clock) | 2x2 | 432.160 | csv | 65536 | 10.5000 | 288.4 | 13 | 1.0154 | 0 | 1.0154 | 1.0341 | 1.85 | 1.5000 | 4.1 | 29 | 0 | 23279 | 0 | 0 | True | True |
| APP-CFIR (image clock) | 2x2 | 416.576 | max_csv_static | 65536 | 10.5000 | 301.9 | 13 | 1.0161 | 0 | 1.0161 | 1.0354 | 1.90 | 1.5000 | 4.1 | 29 | 0 | 12430 | 0 | 0 | True | True |
| APP-DCALC (image clock) | 4x4 | 406.432 | max_csv_static | 65536 | 45.5000 | 5529.0 | 27 | 16.2029 | 0 | 16.2029 | 16.3624 | 0.98 | 17.0000 | 2.8 | 968 | 0 | 12600 | 0 | 0 | True | True |
| APP-DCT (table clock) | 2x2 | 412.704 | csv | 65536 | 12.5000 | 339.6 | 15 | 2.0461 | 0 | 2.0461 | 2.1277 | 3.99 | 2.5000 | 4.7 | 70 | 0 | 13518 | 0 | 0 | True | True |
| APP-DCT (image clock) | 2x2 | 410.240 | max_csv_static | 65536 | 12.5000 | 412.4 | 15 | 2.0465 | 0 | 2.0465 | 2.1399 | 4.56 | 2.5000 | 4.7 | 70 | 0 | 12288 | 0 | 0 | True | True |
| APP-DES (image clock) | 4x4 | 725.768 | max_csv_static | 262144 | 85.0000 | 13150.0 | 26 | 31.6262 | 725768 | 30.6262 | 32.0000 | 4.49 | 32.0000 | 68.9 | 510 | 0 | 77413 | 0 | 0 | True | True |
| APP-FFT (table clock) | 4x4 | 463.264 | csv | 65536 | 16.5000 | 1758.4 | 19 | 4.0131 | 0 | 4.0131 | 4.0503 | 0.93 | 4.5000 | 4.1 | 376 | 0 | 22839 | 0 | 0 | True | True |
| APP-FFT (image clock) | 4x4 | 450.560 | max_csv_static | 65536 | 16.5000 | 1859.4 | 19 | 4.0140 | 0 | 4.0140 | 4.0585 | 1.11 | 4.5000 | 4.1 | 376 | 0 | 12551 | 0 | 0 | True | True |
| APP-FILTERBANK (table clock) | 4x4 | 533.696 | csv | 65536 | 11.5000 | 1624.2 | 14 | 1.7990 | 0 | 1.7990 | 1.8560 | 3.17 | 2.0000 | 10.9 | 354 | 0 | 56933 | 0 | 0 | True | True |
| APP-FILTERBANK (image clock) | 4x4 | 534.304 | max_csv_static | 65536 | 11.5000 | 1723.7 | 14 | 1.8003 | 0 | 1.8003 | 2.0000 | 11.09 | 2.0000 | 12.3 | 354 | 0 | 47348 | 0 | 0 | True | True |
| APP-FIR (image clock) | 4x4 | 424.368 | max_csv_static | 65536 | 44.0000 | 4628.0 | 26 | 15.6391 | 0 | 15.6391 | 16.0000 | 2.31 | 16.0000 | 34.3 | 510 | 0 | 83887 | 0 | 0 | True | True |
| APP-FIRBANK (image clock) | 4x4 | 583.904 | max_csv_static | 262144 | 37.0000 | 5725.0 | 14 | 7.5428 | 583904 | 6.5428 | 7.5666 | 15.65 | 8.0000 | 48.2 | 426 | 0 | 434393 | 0 | 0 | True | True |
| APP-FMRADIO (image clock) | 4x4 | 706.432 | max_csv_static | 65536 | 12.5000 | 2399.4 | 15 | 2.1433 | 0 | 2.1433 | 2.4078 | 12.34 | 2.5000 | 22.6 | 593 | 0 | 12160 | 0 | 0 | True | True |
| APP-MATMULT (table clock) | 4x4 | 432.224 | csv | 65536 | 19.5000 | 1935.5 | 22 | 5.5584 | 0 | 5.5584 | 5.5990 | 0.73 | 6.0000 | 4.1 | 463 | 0 | 23391 | 0 | 0 | True | True |
| APP-MATMULT (image clock) | 4x4 | 418.080 | max_csv_static | 65536 | 19.5000 | 2261.4 | 22 | 5.5608 | 0 | 5.5608 | 5.6023 | 0.75 | 6.0000 | 4.1 | 463 | 0 | 12542 | 0 | 0 | True | True |
| APP-PERFTEST (table clock) | 4x4 | 462.816 | csv | 262144 | 14.5000 | 1619.3 | 17 | 3.0065 | 0 | 3.0065 | 3.0240 | 0.58 | 3.5000 | 4.1 | 369 | 0 | 12610 | 0 | 0 | True | True |
| APP-PERFTEST (image clock) | 4x4 | 448.640 | max_csv_static | 262144 | 14.5000 | 2010.9 | 17 | 3.0068 | 0 | 3.0068 | 3.0247 | 0.60 | 3.5000 | 4.1 | 369 | 0 | 12456 | 0 | 0 | True | True |
| APP-SERPENT (image clock) | 4x4 | 608.864 | max_csv_static | 131072 | 64.0000 | 10958.0 | 26 | 22.7555 | 0 | 22.7555 | 23.2850 | 2.33 | 24.0000 | 59.8 | 510 | 0 | 11396 | 0 | 0 | True | True |
