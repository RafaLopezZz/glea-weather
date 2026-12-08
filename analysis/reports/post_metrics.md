Análisis posterior al congelado del protocolo (8-12-2026). No interviene en la selección de modelos ni en la conclusión principal.

# Métricas posteriores

MAE y sesgo en °C; un sesgo positivo indica sobreestimación. La habilidad se calcula frente a M0 del mismo subconjunto. «—» indica que la métrica no está definida.

Extremos observados: tmin < 5 °C, tmax > 35 °C.

## SHA-256 de las entradas

- `dataset_tmin.csv`: `e20b8332173034afd78750525a7df33c5e32b39def136dfc023da50ad5477077` (verificado con el protocolo)
- `dataset_tmax.csv`: `9d86e70a239119d7ca61e390d3c008cf9b348bbc39cf7793a257283ed763900e` (verificado con el protocolo)
- `test_predictions.csv`: `cefa84e1fa5ba51bd9d3b7039305d4ae481a92763312f0c42507a5a15e2fe73c` (calculado; no consta en el protocolo)

## tmin

| Subconjunto | Modelo | N | MAE | Sesgo | Habilidad | Nota |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Todo el test | M0 | 731 | 1.8383 | 0.0057 | 0.0000 |  |
| Todo el test | Ridge-M1 | 731 | 1.5068 | -0.3622 | 0.1803 |  |
| Todo el test | Ridge-M2 | 731 | 1.5045 | -0.3577 | 0.1816 |  |
| Todo el test | HGB-M1 | 731 | 1.5237 | -0.3762 | 0.1712 |  |
| Todo el test | HGB-M2 | 731 | 1.5379 | -0.3702 | 0.1634 |  |
| Extremos | M0 | 18 | 3.2833 | 3.1278 | 0.0000 | muestra pequeña |
| Extremos | Ridge-M1 | 18 | 2.8800 | 2.8800 | 0.1228 | muestra pequeña |
| Extremos | Ridge-M2 | 18 | 2.8759 | 2.8759 | 0.1241 | muestra pequeña |
| Extremos | HGB-M1 | 18 | 3.1715 | 3.1715 | 0.0341 | muestra pequeña |
| Extremos | HGB-M2 | 18 | 3.2364 | 3.2364 | 0.0143 | muestra pequeña |

Por estación: N / MAE / sesgo / habilidad.

| Modelo | DJF | MAM | JJA | SON |
| --- | --- | --- | --- | --- |
| M0 | 181 / 2.2436 / 0.0414 / 0.0000 | 184 / 1.8478 / -0.2370 / 0.0000 | 184 / 1.3978 / -0.0576 / 0.0000 | 182 / 1.8709 / 0.2797 / 0.0000 |
| Ridge-M1 | 181 / 1.7811 / -0.5441 / 0.2061 | 184 / 1.5453 / -0.1008 / 0.1637 | 184 / 1.2418 / -0.5820 / 0.1116 | 182 / 1.4632 / -0.2233 / 0.2179 |
| Ridge-M2 | 181 / 1.7803 / -0.5422 / 0.2065 | 184 / 1.5407 / -0.0853 / 0.1662 | 184 / 1.2389 / -0.5734 / 0.1137 | 182 / 1.4621 / -0.2315 / 0.2185 |
| HGB-M1 | 181 / 1.8069 / -0.4594 / 0.1947 | 184 / 1.5519 / -0.2790 / 0.1601 | 184 / 1.2062 / -0.4647 / 0.1371 | 182 / 1.5343 / -0.3022 / 0.1799 |
| HGB-M2 | 181 / 1.8247 / -0.4787 / 0.1867 | 184 / 1.5839 / -0.2739 / 0.1429 | 184 / 1.1997 / -0.4095 / 0.1418 | 182 / 1.5481 / -0.3199 / 0.1725 |

## tmax

| Subconjunto | Modelo | N | MAE | Sesgo | Habilidad | Nota |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Todo el test | M0 | 731 | 2.8245 | 0.0089 | 0.0000 |  |
| Todo el test | Ridge-M1 | 731 | 2.3914 | -0.2600 | 0.1533 |  |
| Todo el test | Ridge-M2 | 731 | 2.3852 | -0.2620 | 0.1555 |  |
| Todo el test | HGB-M1 | 731 | 2.3820 | -0.2911 | 0.1566 |  |
| Todo el test | HGB-M2 | 731 | 2.3814 | -0.3104 | 0.1569 |  |
| Extremos | M0 | 71 | 2.0901 | -1.1944 | 0.0000 |  |
| Extremos | Ridge-M1 | 71 | 2.4327 | -2.3401 | -0.1639 |  |
| Extremos | Ridge-M2 | 71 | 2.4252 | -2.3341 | -0.1603 |  |
| Extremos | HGB-M1 | 71 | 2.0784 | -2.0524 | 0.0056 |  |
| Extremos | HGB-M2 | 71 | 2.0706 | -2.0444 | 0.0093 |  |

Por estación: N / MAE / sesgo / habilidad.

| Modelo | DJF | MAM | JJA | SON |
| --- | --- | --- | --- | --- |
| M0 | 181 / 3.2254 / 0.0983 / 0.0000 | 184 / 3.1141 / -0.3174 / 0.0000 | 184 / 2.2125 / 0.0082 / 0.0000 | 182 / 2.7516 / 0.2505 / 0.0000 |
| Ridge-M1 | 181 / 2.8208 / -0.5700 / 0.1254 | 184 / 2.6326 / -0.0315 / 0.1546 | 184 / 1.9539 / -0.5919 / 0.1169 | 182 / 2.1629 / 0.1526 / 0.2140 |
| Ridge-M2 | 181 / 2.8247 / -0.5726 / 0.1242 | 184 / 2.6227 / -0.0370 / 0.1578 | 184 / 1.9398 / -0.5922 / 0.1232 | 182 / 2.1582 / 0.1535 / 0.2157 |
| HGB-M1 | 181 / 2.7385 / -0.4128 / 0.1510 | 184 / 2.7248 / -0.3421 / 0.1250 | 184 / 1.8748 / -0.3001 / 0.1526 | 182 / 2.1939 / -0.1093 / 0.2027 |
| HGB-M2 | 181 / 2.7472 / -0.4622 / 0.1483 | 184 / 2.7368 / -0.3531 / 0.1212 | 184 / 1.8556 / -0.2934 / 0.1613 | 182 / 2.1900 / -0.1334 / 0.2041 |

## ΔMAE M2−M1 en extremos

IC del 95 % por bootstrap pareado por fecha (2000 remuestreos, semilla 42).

| Objetivo | Familia | N | ΔMAE (°C) | IC del 95 % (°C) |
| --- | --- | ---: | ---: | --- |
| tmin | Ridge | 18 | -0.0041 | Sin IC: muestra pequeña |
| tmin | HGB | 18 | 0.0649 | Sin IC: muestra pequeña |
| tmax | Ridge | 71 | -0.0076 | [-0.0135, -0.0022] |
| tmax | HGB | 71 | -0.0077 | [-0.0407, 0.0240] |
