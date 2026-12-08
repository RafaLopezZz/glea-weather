Análisis posterior al congelado; no modifica el protocolo ni los resultados del test principal

# Desfase entre los últimos datos y la fecha estimada

k = D − L en días naturales, donde L es la última fecha con datos de entrada y D la fecha estimada. El experimento congelado corresponde a k = 2.

- Hay un modelo directo por k: sus entradas son L, L−1, …, L−6 y estima D sin pasar por los días intermedios. No es recursivo.
- M0(k) es el valor observado en D − k. Solo se evalúan M0 y M1, con Ridge y HGB.
- Regla de ausentes del protocolo: una fecha requiere el objetivo y los retardos de tmin, tmax y precipitación, aunque M1 no use la precipitación. Para cada k y variable, todos los modelos se evalúan sobre las mismas fechas.
- Particiones por fecha objetivo: entrenamiento 2010–2021, validación 2022–2023 y test 2024–2025. Selección en validación con la rejilla congelada; reajuste con entrenamiento y validación, y una única evaluación en test por k.
- Con k = 2 se reproducen el dataset, los hiperparámetros y las métricas del test congelado (tolerancia 1e-09).

MAE y RMSE en °C. Habilidad = 1 − MAE / MAE(M0). ΔMAE = MAE(M1) − MAE(M0), con IC del 95 % por bootstrap pareado por fecha (2000 remuestreos, semilla 42).

| k | Variable | Modelo | N | MAE | RMSE | Habilidad | ΔMAE | IC 95 % |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| 2 | tmin | M0 | 731 | 1.8383 | 2.3799 | 0.0000 | — | — |
| 2 | tmin | Ridge-M1 | 731 | 1.5068 | 1.9580 | 0.1803 | -0.3315 | [-0.4179, -0.2465] |
| 2 | tmin | HGB-M1 | 731 | 1.5237 | 1.9693 | 0.1712 | -0.3146 | [-0.4035, -0.2277] |
| 2 | tmax | M0 | 731 | 2.8245 | 3.5940 | 0.0000 | — | — |
| 2 | tmax | Ridge-M1 | 731 | 2.3914 | 3.0553 | 0.1533 | -0.4331 | [-0.5517, -0.3182] |
| 2 | tmax | HGB-M1 | 731 | 2.3820 | 3.0569 | 0.1566 | -0.4425 | [-0.5617, -0.3259] |
| 3 | tmin | M0 | 731 | 2.0486 | 2.6232 | 0.0000 | — | — |
| 3 | tmin | Ridge-M1 | 731 | 1.6438 | 2.1152 | 0.1976 | -0.4047 | [-0.5035, -0.3152] |
| 3 | tmin | HGB-M1 | 731 | 1.6486 | 2.1092 | 0.1952 | -0.4000 | [-0.4976, -0.3092] |
| 3 | tmax | M0 | 731 | 3.1248 | 3.9881 | 0.0000 | — | — |
| 3 | tmax | Ridge-M1 | 731 | 2.5221 | 3.2272 | 0.1929 | -0.6027 | [-0.7383, -0.4702] |
| 3 | tmax | HGB-M1 | 731 | 2.5138 | 3.2355 | 0.1955 | -0.6110 | [-0.7525, -0.4700] |
| 4 | tmin | M0 | 731 | 2.1372 | 2.7517 | 0.0000 | — | — |
| 4 | tmin | Ridge-M1 | 731 | 1.6774 | 2.1582 | 0.2152 | -0.4598 | [-0.5629, -0.3637] |
| 4 | tmin | HGB-M1 | 731 | 1.6978 | 2.1741 | 0.2056 | -0.4394 | [-0.5459, -0.3399] |
| 4 | tmax | M0 | 731 | 3.2802 | 4.1777 | 0.0000 | — | — |
| 4 | tmax | Ridge-M1 | 731 | 2.6332 | 3.3346 | 0.1972 | -0.6470 | [-0.8027, -0.5094] |
| 4 | tmax | HGB-M1 | 731 | 2.5903 | 3.3189 | 0.2103 | -0.6899 | [-0.8480, -0.5492] |
| 5 | tmin | M0 | 731 | 2.1923 | 2.8223 | 0.0000 | — | — |
| 5 | tmin | Ridge-M1 | 731 | 1.7233 | 2.2008 | 0.2139 | -0.4690 | [-0.5711, -0.3648] |
| 5 | tmin | HGB-M1 | 731 | 1.7375 | 2.2180 | 0.2075 | -0.4548 | [-0.5659, -0.3403] |
| 5 | tmax | M0 | 731 | 3.4380 | 4.3773 | 0.0000 | — | — |
| 5 | tmax | Ridge-M1 | 731 | 2.6629 | 3.3719 | 0.2254 | -0.7751 | [-0.9340, -0.6265] |
| 5 | tmax | HGB-M1 | 731 | 2.6133 | 3.3383 | 0.2399 | -0.8247 | [-0.9922, -0.6570] |

## Hiperparámetros seleccionados en validación

| k | Variable | Familia | Hiperparámetros |
| ---: | --- | --- | --- |
| 2 | tmin | Ridge | `{"alpha": 0.01}` |
| 2 | tmin | HGB | `{"learning_rate": 0.05, "max_depth": 3, "max_iter": 200}` |
| 2 | tmax | Ridge | `{"alpha": 100}` |
| 2 | tmax | HGB | `{"learning_rate": 0.05, "max_depth": 3, "max_iter": 200}` |
| 3 | tmin | Ridge | `{"alpha": 10}` |
| 3 | tmin | HGB | `{"learning_rate": 0.05, "max_depth": 3, "max_iter": 200}` |
| 3 | tmax | Ridge | `{"alpha": 100}` |
| 3 | tmax | HGB | `{"learning_rate": 0.05, "max_depth": 3, "max_iter": 200}` |
| 4 | tmin | Ridge | `{"alpha": 100}` |
| 4 | tmin | HGB | `{"learning_rate": 0.05, "max_depth": 3, "max_iter": 200}` |
| 4 | tmax | Ridge | `{"alpha": 1000}` |
| 4 | tmax | HGB | `{"learning_rate": 0.05, "max_depth": 3, "max_iter": 200}` |
| 5 | tmin | Ridge | `{"alpha": 100}` |
| 5 | tmin | HGB | `{"learning_rate": 0.05, "max_depth": 3, "max_iter": 200}` |
| 5 | tmax | Ridge | `{"alpha": 1000}` |
| 5 | tmax | HGB | `{"learning_rate": 0.05, "max_depth": 3, "max_iter": 200}` |
