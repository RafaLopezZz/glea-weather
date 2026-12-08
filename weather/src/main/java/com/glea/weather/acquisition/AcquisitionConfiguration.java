package com.glea.weather.acquisition;

import java.nio.file.Path;
import java.time.Clock;

import javax.sql.DataSource;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

import com.glea.weather.aemet.AemetOpenDataClient;
import com.glea.weather.raw.RawFileStore;
import com.glea.weather.station.AemetRunner;

/** Configura la descarga de originales y su carga transaccional. */
@Configuration(proxyBeanMethods = false)
class AcquisitionConfiguration {

    /** Vincula la transacción JDBC al origen de datos de la aplicación. */
    @Bean
    DataSourceTransactionManager acquisitionTransactionManager(DataSource dataSource) {
        return new DataSourceTransactionManager(dataSource);
    }

    /** Expone la plantilla para ejecutar la carga en una única transacción. */
    @Bean
    TransactionTemplate acquisitionTransactionTemplate(DataSourceTransactionManager acquisitionTransactionManager) {
        return new TransactionTemplate(acquisitionTransactionManager);
    }

    /** Configura el almacén de archivos originales en la raíz de datos configurada. */
    @Bean
    RawFileStore rawFileStore(@Value("${glea.raw-root}") String rawRoot) {
        return new RawFileStore(Path.of(rawRoot));
    }

    /** Configura la escritura de manifiestos en la misma raíz que los archivos originales. */
    @Bean
    ManifestWriter manifestWriter(@Value("${glea.raw-root}") String rawRoot) {
        return new ManifestWriter(Path.of(rawRoot));
    }

    /** Proporciona el reloj UTC para registrar los tiempos de descarga y carga. */
    @Bean
    Clock acquisitionClock() {
        return Clock.systemUTC();
    }

    /** Configura el cargador que verifica los archivos originales y los persiste en una transacción. */
    @Bean
    RunLoader runLoader(AcquisitionRunRepository runRepository, ManifestWriter manifestWriter,
            RawFileStore rawFileStore, JdbcClient jdbc, TransactionTemplate acquisitionTransactionTemplate,
            Clock acquisitionClock) {
        return new RunLoader(runRepository, manifestWriter, rawFileStore, jdbc, acquisitionTransactionTemplate,
                acquisitionClock);
    }

    /** Conecta AEMET con el almacenamiento de originales y la carga posterior. */
    @Bean
    AcquisitionService acquisitionService(AemetRunner aemetRunner, AemetOpenDataClient aemetOpenDataClient,
            AcquisitionRunRepository runRepository, RawFileStore rawFileStore, ManifestWriter manifestWriter,
            RunLoader runLoader, Clock acquisitionClock) {
        return new AcquisitionService(aemetRunner::importStationInventory, aemetOpenDataClient::fetchDaily,
                runRepository, rawFileStore, manifestWriter, runLoader, acquisitionClock);
    }
}
