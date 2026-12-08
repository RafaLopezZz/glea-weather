# Resultados del test (2024–2025)

MAE y RMSE en °C. N es el número de fechas comunes por objetivo.

| Objetivo | Modelo | N | MAE | RMSE |
| --- | --- | ---: | ---: | ---: |
| tmin | M0 | 731 | 1.8383 | 2.3799 |
| tmin | Ridge-M1 | 731 | 1.5068 | 1.9580 |
| tmin | Ridge-M2 | 731 | 1.5045 | 1.9538 |
| tmin | HGB-M1 | 731 | 1.5237 | 1.9693 |
| tmin | HGB-M2 | 731 | 1.5379 | 1.9864 |
| tmax | M0 | 731 | 2.8245 | 3.5940 |
| tmax | Ridge-M1 | 731 | 2.3914 | 3.0553 |
| tmax | Ridge-M2 | 731 | 2.3852 | 3.0519 |
| tmax | HGB-M1 | 731 | 2.3820 | 3.0569 |
| tmax | HGB-M2 | 731 | 2.3814 | 3.0514 |

ΔMAE = MAE(M2) − MAE(M1), en °C. IC del 95 % por bootstrap pareado por fecha (2000 remuestreos, semilla 42).

| Objetivo | Familia | N | ΔMAE | IC 95 % | Conclusión |
| --- | --- | ---: | ---: | --- | --- |
| tmin | Ridge | 731 | -0.0024 | [-0.0075, 0.0032] | sin mejora demostrable |
| tmin | HGB | 731 | 0.0142 | [-0.0039, 0.0331] | sin mejora demostrable |
| tmax | Ridge | 731 | -0.0062 | [-0.0140, 0.0013] | sin mejora demostrable |
| tmax | HGB | 731 | -0.0006 | [-0.0226, 0.0214] | sin mejora demostrable |
