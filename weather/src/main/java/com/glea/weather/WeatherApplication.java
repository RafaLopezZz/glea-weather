package com.glea.weather;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

@SpringBootApplication
public class WeatherApplication {

	public static void main(String[] args) {
		SpringApplication application = new SpringApplication(WeatherApplication.class);
		// Evita convertir las opciones --clave=valor en propiedades antes de que el comando las valide.
		application.setAddCommandLineProperties(false);
		application.run(args);
	}

}
