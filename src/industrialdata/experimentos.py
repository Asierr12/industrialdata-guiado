"""A7: completar la misma agregación en ambos motores. Leer docs/EXPERIMENTOS.md."""
import pandas as pd

COLUMNS = ['machine_id', 'hour', 'mean_power', 'n']


def pandas_agregar(df):
    """Solo power; agrupar por machine_id y hora UTC.
    Devolver DataFrame: machine_id, hour (YYYY-MM-DD HH:00:00), mean_power, n.
    n cuenta observaciones. Ordenar machine_id/hour y reiniciar índice.
    """
    power = df.loc[df['variable'] == 'power', ['machine_id', 'timestamp_utc', 'value']].copy()
    ts = pd.to_datetime(power['timestamp_utc'], utc=True)
    power['hour'] = ts.dt.floor('h').dt.strftime('%Y-%m-%d %H:00:00')
    power['value'] = power['value'].astype('float64')
    out = (power.groupby(['machine_id', 'hour'], as_index=False)
                .agg(mean_power=('value', 'mean'), n=('value', 'size')))
    out['n'] = out['n'].astype('int64')
    return out.sort_values(['machine_id', 'hour']).reset_index(drop=True)[COLUMNS]


def spark_agregar(df):
    """Mismo contrato que pandas_agregar. Recibe Spark DataFrame, devuelve pandas.
    Usar operaciones Spark antes de recoger la agregación con toPandas().
    """
    from pyspark.sql import functions as F
    # La sesión se crea con spark.sql.session.timeZone=UTC: el truncado es en hora UTC.
    ts = F.to_timestamp(F.col('timestamp_utc'))
    out = (df.filter(F.col('variable') == 'power')
             .withColumn('hour', F.date_format(F.date_trunc('hour', ts), 'yyyy-MM-dd HH:00:00'))
             .groupBy('machine_id', 'hour')
             .agg(F.avg(F.col('value').cast('double')).alias('mean_power'),
                  F.count(F.lit(1)).alias('n'))
             .orderBy('machine_id', 'hour')
             .toPandas())
    out['n'] = out['n'].astype('int64')
    return out[COLUMNS].reset_index(drop=True)
