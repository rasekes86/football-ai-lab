# Reforma V4 · Fútbol · 10-12-2026

## Objetivo
Mejorar la fiabilidad de las probabilidades, la trazabilidad de las cuotas y las decisiones de abstención. La prioridad **no es maximizar el porcentaje de acierto**, sino mejorar Brier/logloss y contrastar si el rendimiento sobre ofertas reales es distinto de cero.

## Hallazgos a la fecha
- El XGBoost temporal (6.901 registros, holdout) no supera a Poisson/Elo en la **misma** muestra de 1.309 partidos: Brier 0,202362 frente a 0,199323. Se mantiene experimental.
- El Top 3 evaluado suma 561 pronósticos liquidados y 79,68 % de acierto, pero su subconjunto con cotización observada (105) presenta ROI simulado -3,16 %. Estas bases no son intercambiables.
- Las adicionales con cuota API registrada muestran pérdidas simuladas; segmentos positivos de muestra pequeña (p.ej. ambos marcan) no constituyen una estrategia validada.
- La auditoría de pesos de Poisson/Elo eligió el 0,60 sobre entrenamiento, pero no alcanzó el umbral de mejora establecido en holdout: **no se modifica** el 0,30 en producción.

## Implantado
- `src/football_ai_lab/decision_audit.py` analiza sin red los **originales** de `output/seguimiento_selecciones.csv`, su cobertura de cotizaciones y las adicionales >1,50 por separado.
- Las cuotas se exigen realmente archivadas antes del partido; indicativas, ausentes y posteriores quedan excluidas de la rentabilidad observada.
- Se informa calibración por mercado/liga, Brier/logloss, número de partidos únicos, retorno hipotético por tipo de selección y volumen excluido.
- El workflow semanal de ML incluye la auditoría y publica `output_ml/decision_audit.json`.
- Tests sintéticos verifican no mutación, prepartido y separación de contratos.

## Puerta de promoción
1. No mezclar backtests, reconstituciones, top3 teórico y precios reales.
2. Exigir disponibilidad temporal de la etiqueta al entrenar. El CSV actual **no tiene timestamp de liquidación**, así que se impide aprender automáticamente con resultados retrotraídos; el informe identifica este bloqueo.
3. Guardar para nuevas liquidaciones una fecha fiable de verificación, sin reescribir originales, antes de habilitar calibración prequential en fútbol.
4. Promover un challenger solo tras Brier **y** logloss superiores sobre un holdout prospectivo, muestras por mercado con intervalos de incertidumbre y validación de cuotas reales al mismo contrato.
5. Conservar consenso Poisson/Elo, Top 3 histórico, presupuesto gratis y alertas hasta que el challenger supere el proceso.

Ejecutar: `PYTHONPATH=src python -m football_ai_lab.decision_audit`.

**No se ha cambiado automáticamente el selector ni la operación diaria de producción.** La separación es deliberada: el ROI retrospectivo no prueba una ventaja en próximos partidos.
