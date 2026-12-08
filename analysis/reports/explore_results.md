Exploratorio (8-12-2026). Evaluado solo en validación; el test permanece reservado. No modifica la conclusión principal del proyecto.

## Cobertura de las fechas comunes

Se exige objetivo y M3 completos para todos los modelos. Los motivos pueden solaparse; la columna «Perdidas» cuenta cada fecha una sola vez. No se imputa precipitación.

| Objetivo | Partición | Calendario | Conservadas | Perdidas | Objetivo ausente | Variables de M2 | dry_days | prec_30 | prec_90 | Validación M2 del protocolo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| tmin | Entrenamiento | 4383 | 3927 | 456 | 6 | 119 | 105 | 194 | 434 | — |
| tmin | Validación | 730 | 521 | 209 | 7 | 122 | 91 | 120 | 180 | 604 |
| tmax | Entrenamiento | 4383 | 3929 | 454 | 4 | 119 | 105 | 194 | 434 | — |
| tmax | Validación | 730 | 520 | 210 | 7 | 122 | 91 | 120 | 180 | 603 |

## Hiperparámetros elegidos

Menor MAE medio en cinco pliegues temporales dentro del entrenamiento. En caso de empate se conserva el primer candidato de la rejilla. La validación no participa en la elección.

| Objetivo | Familia | Configuración | Hiperparámetros | MAE medio de CV (°C) |
| --- | --- | --- | --- | --- |
| tmin | Ridge | M1 | alpha=10 | 1,5283 |
| tmin | Ridge | M2 | alpha=10 | 1,5365 |
| tmin | Ridge | M3 | alpha=10 | 1,5410 |
| tmin | HGB | M1 | max_depth=3, learning_rate=0.05, max_iter=100, min_samples_leaf=20 | 1,5548 |
| tmin | HGB | M2 | max_depth=3, learning_rate=0.05, max_iter=100, min_samples_leaf=20 | 1,5510 |
| tmin | HGB | M3 | max_depth=3, learning_rate=0.05, max_iter=100, min_samples_leaf=20 | 1,5599 |
| tmax | Ridge | M1 | alpha=10 | 2,4209 |
| tmax | Ridge | M2 | alpha=10 | 2,4298 |
| tmax | Ridge | M3 | alpha=10 | 2,4259 |
| tmax | HGB | M1 | max_depth=2, learning_rate=0.02, max_iter=400, min_samples_leaf=50 | 2,4483 |
| tmax | HGB | M2 | max_depth=2, learning_rate=0.02, max_iter=400, min_samples_leaf=50 | 2,4402 |
| tmax | HGB | M3 | max_depth=2, learning_rate=0.02, max_iter=400, min_samples_leaf=50 | 2,4404 |

## Métricas de validación

Sesgo = predicho − observado. M0 usa la persistencia D−2.

| Objetivo | Familia | Configuración | N | MAE (°C) | RMSE (°C) | Sesgo (°C) |
| --- | --- | --- | --- | --- | --- | --- |
| tmin | — | M0 | 521 | 1,7094 | 2,2597 | 0,0173 |
| tmin | Ridge | M1 | 521 | 1,4615 | 1,8984 | -0,2746 |
| tmin | Ridge | M2 | 521 | 1,4633 | 1,8958 | -0,2674 |
| tmin | Ridge | M3 | 521 | 1,4694 | 1,9024 | -0,2562 |
| tmin | HGB | M1 | 521 | 1,4591 | 1,9206 | -0,2867 |
| tmin | HGB | M2 | 521 | 1,4554 | 1,9135 | -0,2927 |
| tmin | HGB | M3 | 521 | 1,4535 | 1,9142 | -0,2659 |
| tmax | — | M0 | 520 | 2,4569 | 3,1446 | 0,0196 |
| tmax | Ridge | M1 | 520 | 2,3237 | 2,9112 | -0,7399 |
| tmax | Ridge | M2 | 520 | 2,3197 | 2,9102 | -0,7385 |
| tmax | Ridge | M3 | 520 | 2,3185 | 2,9092 | -0,7162 |
| tmax | HGB | M1 | 520 | 2,3173 | 2,9439 | -0,7945 |
| tmax | HGB | M2 | 520 | 2,3179 | 2,9433 | -0,7753 |
| tmax | HGB | M3 | 520 | 2,3259 | 2,9531 | -0,8121 |

## Extremos de validación

Según el valor observado: tmin < 5 °C y tmax > 35 °C.

| Objetivo | Familia | Configuración | N | MAE (°C) | Nota |
| --- | --- | --- | --- | --- | --- |
| tmin | — | M0 | 30 | 1,6567 |  |
| tmin | Ridge | M1 | 30 | 1,9419 |  |
| tmin | Ridge | M2 | 30 | 1,9202 |  |
| tmin | Ridge | M3 | 30 | 1,9757 |  |
| tmin | HGB | M1 | 30 | 2,3232 |  |
| tmin | HGB | M2 | 30 | 2,2963 |  |
| tmin | HGB | M3 | 30 | 2,3752 |  |
| tmax | — | M0 | 75 | 2,0320 |  |
| tmax | Ridge | M1 | 75 | 2,6970 |  |
| tmax | Ridge | M2 | 75 | 2,6959 |  |
| tmax | Ridge | M3 | 75 | 2,7680 |  |
| tmax | HGB | M1 | 75 | 2,5272 |  |
| tmax | HGB | M2 | 75 | 2,5405 |  |
| tmax | HGB | M3 | 75 | 2,6374 |  |

## Diferencias de MAE en validación

IC del 95 % por bootstrap pareado (2000 réplicas, semilla 42). ΔMAE negativo favorece a la primera configuración; si el IC incluye 0, no hay mejora demostrable.

| Objetivo | Familia | Comparación | N | ΔMAE (°C) | IC 95 % inferior | IC 95 % superior |
| --- | --- | --- | --- | --- | --- | --- |
| tmin | Ridge | M3−M1 | 521 | 0,0079 | -0,0015 | 0,0170 |
| tmin | Ridge | M3−M2 | 521 | 0,0062 | -0,0014 | 0,0137 |
| tmin | Ridge | M2−M1 | 521 | 0,0017 | -0,0038 | 0,0074 |
| tmin | HGB | M3−M1 | 521 | -0,0056 | -0,0169 | 0,0055 |
| tmin | HGB | M3−M2 | 521 | -0,0019 | -0,0105 | 0,0066 |
| tmin | HGB | M2−M1 | 521 | -0,0037 | -0,0117 | 0,0043 |
| tmax | Ridge | M3−M1 | 520 | -0,0052 | -0,0235 | 0,0112 |
| tmax | Ridge | M3−M2 | 520 | -0,0012 | -0,0179 | 0,0145 |
| tmax | Ridge | M2−M1 | 520 | -0,0040 | -0,0120 | 0,0021 |
| tmax | HGB | M3−M1 | 520 | 0,0086 | -0,0112 | 0,0286 |
| tmax | HGB | M3−M2 | 520 | 0,0080 | -0,0042 | 0,0198 |
| tmax | HGB | M2−M1 | 520 | 0,0006 | -0,0156 | 0,0175 |

## Bordes de la rejilla HGB

`min_samples_leaf` solo tiene dos valores, por lo que siempre se elige un extremo.

| Objetivo | Configuración | max_depth | learning_rate | max_iter | min_samples_leaf |
| --- | --- | --- | --- | --- | --- |
| tmin | M1 | No | No | Sí | Sí |
| tmin | M2 | No | No | Sí | Sí |
| tmin | M3 | No | No | Sí | Sí |
| tmax | M1 | Sí | Sí | Sí | Sí |
| tmax | M2 | Sí | Sí | Sí | Sí |
| tmax | M3 | Sí | Sí | Sí | Sí |
