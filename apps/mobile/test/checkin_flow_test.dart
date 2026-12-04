import 'dart:async';
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import 'package:uniselecciones/app/auth_controller.dart';
import 'package:uniselecciones/app/theme.dart';
import 'package:uniselecciones/features/home/presentation/checkin_qr.dart';
import 'package:uniselecciones/features/home/presentation/role_workspace_screen.dart';

void main() {
  group('check-in del jugador', () {
    testWidgets(
      'envía el entrenamiento elegido con JWT y evita registros repetidos',
      (tester) async {
        final requests = <http.Request>[];
        final pendingResponse = Completer<http.Response>();
        final client = MockClient((request) async {
          requests.add(request);
          if (request.url.path == '/auth/login') return _loginResponse();
          if (request.url.path == '/workspace') return _workspaceResponse();
          if (request.url.path == '/jugador/entrenamientos/124/checkin') {
            return pendingResponse.future;
          }
          return http.Response('{}', 404);
        });
        final auth = await _authenticatedPlayer(client);
        addTearDown(auth.dispose);

        await tester.pumpWidget(_playerApp(auth));
        await tester.pumpAndSettle();

        final selectedTrainingButton = find.byKey(
          const ValueKey('check-in-124'),
        );
        await tester.ensureVisible(selectedTrainingButton);
        await tester.tap(selectedTrainingButton);
        await tester.pump();

        expect(find.text('Registrando...'), findsOneWidget);
        final submitted = requests
            .where(
              (request) =>
                  request.url.path == '/jugador/entrenamientos/124/checkin',
            )
            .toList();
        expect(submitted, hasLength(1));
        expect(submitted.single.method, 'POST');
        expect(
          submitted.single.headers['authorization'],
          'Bearer token-de-prueba',
        );

        await tester.tap(selectedTrainingButton);
        await tester.pump();
        expect(
          requests.where(
            (request) =>
                request.url.path == '/jugador/entrenamientos/124/checkin',
          ),
          hasLength(1),
        );

        pendingResponse.complete(
          _jsonResponse({
            'id_entrenamiento': 124,
            'id_jugador': 77,
            'estado': 'presente',
          }, statusCode: 201),
        );
        await tester.pumpAndSettle();

        expect(find.text('Asistencia registrada'), findsOneWidget);
        expect(
          find.text('Asistencia registrada correctamente.'),
          findsOneWidget,
        );
        await tester.tap(selectedTrainingButton);
        await tester.pump();
        expect(
          requests.where(
            (request) =>
                request.url.path == '/jugador/entrenamientos/124/checkin',
          ),
          hasLength(1),
        );
      },
    );

    testWidgets('muestra errores del servidor y deja reintentar', (
      tester,
    ) async {
      var checkInAttempts = 0;
      final client = MockClient((request) async {
        if (request.url.path == '/auth/login') return _loginResponse();
        if (request.url.path == '/workspace') return _workspaceResponse();
        if (request.url.path == '/jugador/entrenamientos/123/checkin') {
          checkInAttempts++;
          if (checkInAttempts == 1) {
            return _jsonResponse({
              'detail': 'El check-in está disponible 30 minutos antes y durante el entrenamiento.',
            }, statusCode: 409);
          }
          return _jsonResponse({
            'id_entrenamiento': 123,
            'id_jugador': 77,
            'estado': 'presente',
          }, statusCode: 201);
        }
        return http.Response('{}', 404);
      });
      final auth = await _authenticatedPlayer(client);
      addTearDown(auth.dispose);

      await tester.pumpWidget(_playerApp(auth));
      await tester.pumpAndSettle();
      final button = find.byKey(const ValueKey('check-in-123'));
      await tester.ensureVisible(button);

      await tester.tap(button);
      await tester.pumpAndSettle();
      expect(
        find.text(
          'El check-in está disponible 30 minutos antes y durante el entrenamiento.',
        ),
        findsOneWidget,
      );
      expect(find.text('Registrar asistencia'), findsNWidgets(2));

      await tester.tap(button);
      await tester.pumpAndSettle();
      expect(checkInAttempts, 2);
      expect(find.text('Asistencia registrada'), findsOneWidget);
    });

    testWidgets('muestra pérdida de conexión sin bloquear otro intento', (
      tester,
    ) async {
      var checkInAttempts = 0;
      final client = MockClient((request) async {
        if (request.url.path == '/auth/login') return _loginResponse();
        if (request.url.path == '/workspace') return _workspaceResponse();
        if (request.url.path == '/jugador/entrenamientos/123/checkin') {
          checkInAttempts++;
          throw http.ClientException('conexión interrumpida', request.url);
        }
        return http.Response('{}', 404);
      });
      final auth = await _authenticatedPlayer(client);
      addTearDown(auth.dispose);

      await tester.pumpWidget(_playerApp(auth));
      await tester.pumpAndSettle();
      final button = find.byKey(const ValueKey('check-in-123'));
      await tester.ensureVisible(button);

      await tester.tap(button);
      await tester.pumpAndSettle();
      expect(
        find.text(
          'No se pudo conectar con la API. Comprueba tu conexión e inténtalo de nuevo.',
        ),
        findsOneWidget,
      );
      expect(find.text('Registrar asistencia'), findsNWidgets(2));

      await tester.tap(button);
      await tester.pumpAndSettle();
      expect(checkInAttempts, 2);
    });

    testWidgets('un QR válido registra el entrenamiento al que pertenece', (
      tester,
    ) async {
      final requests = <http.Request>[];
      final client = MockClient((request) async {
        requests.add(request);
        if (request.url.path == '/auth/login') return _loginResponse();
        if (request.url.path == '/workspace') return _workspaceResponse();
        if (request.url.path == '/jugador/entrenamientos/124/checkin') {
          return _jsonResponse({
            'id_entrenamiento': 124,
            'id_jugador': 77,
            'estado': 'presente',
          }, statusCode: 201);
        }
        return http.Response('{}', 404);
      });
      final auth = await _authenticatedPlayer(client);
      addTearDown(auth.dispose);

      await tester.pumpWidget(
        _playerApp(
          auth,
          checkInQrCameraBuilder: (context, onCodeDetected, fallbackBuilder) =>
              Center(
                child: FilledButton(
                  key: const ValueKey('simulate-qr-scan'),
                  onPressed: () =>
                      onCodeDetected(TrainingCheckInQr.payloadFor(124)),
                  child: const Text('Simular lectura'),
                ),
              ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.ensureVisible(
        find.byKey(const ValueKey('scan-check-in-qr')),
      );
      await tester.tap(find.byKey(const ValueKey('scan-check-in-qr')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('simulate-qr-scan')));
      await tester.pumpAndSettle();

      expect(
        requests.where(
          (request) =>
              request.url.path == '/jugador/entrenamientos/124/checkin',
        ),
        hasLength(1),
      );
      expect(find.text('Asistencia registrada'), findsOneWidget);
    });

    testWidgets('rechaza por UI un QR de un entrenamiento ajeno', (
      tester,
    ) async {
      var checkInAttempts = 0;
      final client = MockClient((request) async {
        if (request.url.path == '/auth/login') return _loginResponse();
        if (request.url.path == '/workspace') return _workspaceResponse();
        if (request.url.path.contains('/checkin')) checkInAttempts++;
        return http.Response('{}', 404);
      });
      final auth = await _authenticatedPlayer(client);
      addTearDown(auth.dispose);

      await tester.pumpWidget(
        _playerApp(
          auth,
          checkInQrCameraBuilder: (context, onCodeDetected, fallbackBuilder) =>
              Center(
                child: FilledButton(
                  key: const ValueKey('simulate-qr-scan'),
                  onPressed: () =>
                      onCodeDetected(TrainingCheckInQr.payloadFor(999)),
                  child: const Text('Simular lectura'),
                ),
              ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.ensureVisible(
        find.byKey(const ValueKey('scan-check-in-qr')),
      );
      await tester.tap(find.byKey(const ValueKey('scan-check-in-qr')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('simulate-qr-scan')));
      await tester.pumpAndSettle();

      expect(checkInAttempts, 0);
      expect(
        find.text('El QR no corresponde a un entrenamiento de tu selección.'),
        findsOneWidget,
      );
    });

    testWidgets('permite volver al registro manual si no hay cámara', (
      tester,
    ) async {
      final client = MockClient((request) async {
        if (request.url.path == '/auth/login') return _loginResponse();
        if (request.url.path == '/workspace') return _workspaceResponse();
        return http.Response('{}', 404);
      });
      final auth = await _authenticatedPlayer(client);
      addTearDown(auth.dispose);

      await tester.pumpWidget(
        _playerApp(
          auth,
          checkInQrCameraBuilder: (context, onCodeDetected, fallbackBuilder) =>
              fallbackBuilder('No se encontró cámara.'),
        ),
      );
      await tester.pumpAndSettle();

      await tester.ensureVisible(
        find.byKey(const ValueKey('scan-check-in-qr')),
      );
      await tester.tap(find.byKey(const ValueKey('scan-check-in-qr')));
      await tester.pumpAndSettle();
      expect(find.text('No se encontró cámara.'), findsOneWidget);

      await tester.tap(
        find.descendant(
          of: find.byType(CheckInScannerFallbackPanel),
          matching: find.text('Volver al registro manual'),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('check-in-123')), findsOneWidget);
      expect(find.byKey(const ValueKey('check-in-124')), findsOneWidget);
    });
  });
}

Future<AuthController> _authenticatedPlayer(MockClient client) async {
  final auth = AuthController(client: client);
  final authenticated = await auth.login(
    email: 'jugador@example.test',
    password: 'clave-de-prueba',
  );
  expect(authenticated, isTrue);
  return auth;
}

Widget _playerApp(
  AuthController auth, {
  CheckInQrCameraBuilder? checkInQrCameraBuilder,
}) => ChangeNotifierProvider.value(
  value: auth,
  child: MaterialApp(
    theme: AppTheme.light,
    home: RoleWorkspaceScreen(
      role: 'jugador',
      checkInQrCameraBuilder: checkInQrCameraBuilder,
    ),
  ),
);

http.Response _loginResponse() => _jsonResponse({
  'access_token': 'token-de-prueba',
  'user': {
    'id_usuario': 41,
    'rol': 'jugador',
    'nombre_completo': 'Ana Jugadora',
    'universidad': 'Universidad Autónoma de Aguascalientes',
    'requiere_cambio_clave': false,
  },
});

http.Response _workspaceResponse() => _jsonResponse({
  'rol': 'jugador',
  'usuario': {'id_usuario': 41},
  'selecciones': [
    {
      'id_seleccion': 7,
      'nombre': 'Gallos UAA',
      'rama': 'M',
      'activa': true,
      'entrenador': 'Entrenador',
    },
  ],
  'jugadores': [
    {
      'id_jugador': 77,
      'id_seleccion': 7,
      'id_usuario': 41,
      'nombre': 'Ana Jugadora',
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
      'fecha_hora': '2026-12-10T18:00:00',
      'tipo': 'Táctico',
      'duracion_min': 90,
      'seleccion': 'Gallos UAA',
      'sede': 'Cancha Norte',
    },
    {
      'id_entrenamiento': 124,
      'id_seleccion': 7,
      'fecha_hora': '2026-12-12T18:00:00',
      'tipo': 'Tiro',
      'duracion_min': 60,
      'seleccion': 'Gallos UAA',
      'sede': 'Cancha Norte',
    },
  ],
  'partidos': <Object>[],
  'lesiones': <Object>[],
  'rutinas': <Object>[],
  'estadisticas': <Object>[],
});

http.Response _jsonResponse(
  Map<String, dynamic> payload, {
  int statusCode = 200,
}) => http.Response(
  jsonEncode(payload),
  statusCode,
  headers: const {'content-type': 'application/json'},
);
