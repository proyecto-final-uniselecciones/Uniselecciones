import 'dart:convert';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:integration_test/integration_test.dart';
import 'package:provider/provider.dart';
import 'package:uniselecciones/app/auth_controller.dart';
import 'package:uniselecciones/app/theme.dart';
import 'package:uniselecciones/features/home/presentation/role_workspace_screen.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('permiso de cámara rechazado ofrece el registro manual', (
    tester,
  ) async {
    final client = MockClient((request) async {
      if (request.url.path == '/auth/login') {
        return _json({
          'access_token': 'token-de-integracion',
          'user': {
            'id_usuario': 41,
            'rol': 'jugador',
            'nombre_completo': 'Jugadora de prueba',
            'universidad': 'Universidad Autónoma de Aguascalientes',
            'requiere_cambio_clave': false,
          },
        });
      }
      if (request.url.path == '/workspace') {
        return _json(_workspace());
      }
      return http.Response('{}', 404);
    });
    final auth = AuthController(client: client);
    addTearDown(auth.dispose);
    expect(
      await auth.login(
        email: 'jugadora@example.test',
        password: 'clave-de-integracion',
      ),
      isTrue,
    );

    await tester.pumpWidget(
      ChangeNotifierProvider.value(
        value: auth,
        child: MaterialApp(
          theme: AppTheme.light,
          home: const RoleWorkspaceScreen(role: 'jugador'),
        ),
      ),
    );
    await tester.pumpAndSettle();
    final scanButton = find.byKey(const ValueKey('scan-check-in-qr'));
    await tester.ensureVisible(scanButton);
    await tester.pumpAndSettle();
    await tester.tap(scanButton);
    await tester.pump();
    await tester.pump(const Duration(seconds: 2));

    expect(
      find.textContaining('No se concedió permiso para usar la cámara.'),
      findsOneWidget,
    );
    expect(find.text('Volver al registro manual'), findsOneWidget);

    await tester.tap(find.text('Volver al registro manual'));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('check-in-123')), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
}

Map<String, dynamic> _workspace() => {
  'rol': 'jugador',
  'usuario': {'id_usuario': 41},
  'selecciones': [
    {
      'id_seleccion': 7,
      'nombre': 'Gallos UAA',
      'rama': 'M',
      'activa': true,
      'entrenador': 'Entrenador de prueba',
    },
  ],
  'jugadores': [
    {
      'id_jugador': 77,
      'id_seleccion': 7,
      'id_usuario': 41,
      'nombre': 'Jugadora de prueba',
      'posicion': 'alero',
      'numero': 10,
      'estado': 'activo',
      'disponible': true,
    },
  ],
  'entrenamientos': [
    {
      'id_entrenamiento': 123,
      'id_seleccion': 7,
      'fecha_hora': '2026-12-05T18:00:00',
      'tipo': 'Prueba de permiso de cámara',
      'duracion_min': 90,
      'seleccion': 'Gallos UAA',
      'sede': 'Cancha Norte',
    },
  ],
  'partidos': <Object>[],
  'lesiones': <Object>[],
  'rutinas': <Object>[],
  'estadisticas': <Object>[],
};

http.Response _json(Map<String, dynamic> payload) => http.Response(
  jsonEncode(payload),
  200,
  headers: const {'content-type': 'application/json'},
);
