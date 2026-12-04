import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import 'package:uniselecciones/app/auth_controller.dart';
import 'package:uniselecciones/app/theme.dart';
import 'package:uniselecciones/features/home/presentation/coach_management_screen.dart';

void main() {
  testWidgets('muestra entrenamientos y el formulario al programarlos', (
    tester,
  ) async {
    final client = MockClient((request) async {
      switch (request.url.path) {
        case '/auth/login':
          return _json({
            'access_token': 'token-de-prueba',
            'user': {
              'id_usuario': 16,
              'rol': 'entrenador',
              'nombre_completo': 'Ana Valero',
              'universidad': 'Universidad Autónoma de Aguascalientes',
              'requiere_cambio_clave': false,
            },
          });
        case '/entrenador/catalogos':
          return _json({
            'selecciones': [
              {'id_seleccion': 1000001, 'nombre': 'Gallos Uaa Femenil', 'rama': 'F'},
            ],
            'jugadores': [
              {
                'id_jugador': 101,
                'id_seleccion': 1000001,
                'nombre': 'Jugadora de prueba',
                'numero': 10,
                'posicion': 'alero',
                'disponible': true,
                'estado': 'activo',
              },
            ],
            'sedes': [
              {'id_sede': 15, 'nombre': 'Cancha UAA', 'tipo': 'interior'},
            ],
            'partidos': <Object>[],
          });
        case '/workspace':
          return _json({
            'entrenamientos': [
              {
                'id_entrenamiento': 1033335,
                'id_seleccion': 1000001,
                'fecha_hora': '2026-12-04T02:15:00',
                'tipo': 'PRUEBA QR ISSUE 46 DB - escaneo',
                'duracion_min': 90,
                'seleccion': 'Gallos Uaa Femenil',
                'sede': 'Cancha UAA',
              },
            ],
            'rutinas': <Object>[],
            'lesiones': <Object>[],
            'partidos': <Object>[],
          });
        default:
          return _json({}, statusCode: 404);
      }
    });
    final auth = AuthController(client: client);
    addTearDown(auth.dispose);
    expect(
      await auth.login(
        email: 'al123456@edu.uaa.mx',
        password: 'clave-de-prueba',
      ),
      isTrue,
    );

    await tester.pumpWidget(
      ChangeNotifierProvider.value(
        value: auth,
        child: MaterialApp(
          theme: AppTheme.light,
          home: const CoachManagementScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('PRUEBA QR ISSUE 46 DB - escaneo'), findsOneWidget);
    await tester.tap(find.text('Programar entrenamiento').first);
    await tester.pumpAndSettle();

    expect(find.text('Programar entrenamiento'), findsNWidgets(2));
    expect(find.text('Gallos Uaa Femenil'), findsOneWidget);
    expect(find.text('Instalación'), findsOneWidget);
    expect(find.text('Tipo: técnica, físico, táctica…'), findsOneWidget);
    expect(find.text('Duración en minutos'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
}

http.Response _json(Map<String, dynamic> value, {int statusCode = 200}) =>
    http.Response(
      jsonEncode(value),
      statusCode,
      headers: const {'content-type': 'application/json'},
    );
