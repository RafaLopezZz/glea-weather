package com.glea.weather;

import java.util.Map;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.WebApplicationType;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.event.ApplicationEnvironmentPreparedEvent;
import org.springframework.context.ApplicationListener;
import org.springframework.core.env.MapPropertySource;

@SpringBootApplication
public class WeatherApplication {

	public static void main(String[] args) {
		createApplication(args).run(args);
	}

	static SpringApplication createApplication(String[] args) {
		SpringApplication application = new SpringApplication(WeatherApplication.class);
		// Evita convertir las opciones --clave=valor en propiedades antes de que el comando las valide.
		application.setAddCommandLineProperties(false);
		WebApplicationType mode = args.length == 1 && "--serve".equals(args[0])
				? WebApplicationType.SERVLET : WebApplicationType.NONE;
		application.setWebApplicationType(mode);
		// Spring vuelve a enlazar el tipo al cargar la configuración; solo lo decide el comando.
		application.addListeners((ApplicationListener<ApplicationEnvironmentPreparedEvent>) event ->
				event.getEnvironment().getPropertySources().addFirst(new MapPropertySource("weatherCommandMode",
						Map.of("spring.main.web-application-type", mode.name()))));
		return application;
	}

}
