import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import 'package:uniselecciones/app/auth_controller.dart';
import 'package:uniselecciones/app/theme.dart';
import 'package:uniselecciones/features/matches/presentation/match_calendar_screen.dart';

void main() {
  testWidgets('carga partidos pendientes y terminados de la API autenticada', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(393, 852);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    final workspaceRequests = <http.Request>[];
    final auth = AuthController(
      client: MockClient((request) async {
        if (request.url.path == '/auth/login') return _loginResponse();
        if (request.url.path == '/workspace') {
          workspaceRequests.add(request);
          return _json(_workspaceWithMatches());
        }
        return http.Response('{}', 404);
      }),
    );
    addTearDown(auth.dispose);
    expect(
      await auth.login(email: 'jugadora@example.test', password: 'prueba'),
      isTrue,
    );

    await tester.pumpWidget(
      ChangeNotifierProvider.value(
        value: auth,
        child: MaterialApp(
          theme: AppTheme.light,
          home: const MatchCalendarScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(workspaceRequests, hasLength(1));
    expect(
      workspaceRequests.single.headers['authorization'],
      'Bearer token-de-prueba',
    );
    expect(find.text('Partidos pendientes'), findsOneWidget);
    expect(find.text('Gallos UAA vs Rival Norte'), findsOneWidget);
    expect(find.text('Partidos terminados'), findsOneWidget);
    expect(find.text('Gallos UAA Femenil vs Rival Sur'), findsOneWidget);
    expect(find.textContaining('Finalizado'), findsOneWidget);
    expect(find.text('88 - 76'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('muestra error de API y permite volver a cargar el calendario', (
    tester,
  ) async {
    var workspaceAttempts = 0;
    final auth = AuthController(
      client: MockClient((request) async {
        if (request.url.path == '/auth/login') return _loginResponse();
        if (request.url.path == '/workspace') {
          workspaceAttempts++;
          if (workspaceAttempts == 1) {
            return _json({
              'detail': 'Servicio temporalmente no disponible.',
            }, statusCode: 503);
          }
          return _json(_workspaceWithMatches());
        }
        return http.Response('{}', 404);
      }),
    );
    addTearDown(auth.dispose);
    expect(
      await auth.login(email: 'jugadora@example.test', password: 'prueba'),
      isTrue,
    );

    await tester.pumpWidget(
      ChangeNotifierProvider.value(
        value: auth,
        child: MaterialApp(
          theme: AppTheme.light,
          home: const MatchCalendarScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Servicio temporalmente no disponible.'), findsOneWidget);
    await tester.tap(find.text('Volver a intentar'));
    await tester.pumpAndSettle();

    expect(workspaceAttempts, 2);
    expect(find.text('Partidos pendientes'), findsOneWidget);
    expect(find.text('Gallos UAA vs Rival Norte'), findsOneWidget);
  });
}

http.Response _loginResponse() => _json({
  'access_token': 'token-de-prueba',
  'user': {
    'id_usuario': 41,
    'rol': 'jugador',
    'nombre_completo': 'Ana Jugadora',
    'universidad': 'Universidad Autónoma de Aguascalientes',
    'requiere_cambio_clave': false,
  },
});

Map<String, dynamic> _workspaceWithMatches() => {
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
    {
      'id_seleccion': 8,
      'nombre': 'Gallos UAA Femenil',
      'rama': 'F',
      'activa': true,
      'entrenador': 'Entrenadora',
    },
  ],
  'partidos': [
    {
      'id_partido': 501,
      'id_seleccion_calendario': 7,
      'id_sel_local': 7,
      'id_sel_visita': null,
      'seleccion_local': 'Gallos UAA',
      'seleccion_visita': 'Rival Norte',
      'estado': 'programado',
      'fecha_hora': '2026-12-05T18:00:00',
      'sede': 'Cancha Norte',
      'torneo': 'Copa de prueba',
      'marcador_local': null,
      'marcador_visita': null,
    },
    {
      'id_partido': 502,
      'id_seleccion_calendario': 8,
      'id_sel_local': 8,
      'id_sel_visita': null,
      'seleccion_local': 'Gallos UAA Femenil',
      'seleccion_visita': 'Rival Sur',
      'estado': 'finalizado',
      'fecha_hora': '2026-11-28T17:00:00',
      'sede': 'Cancha Sur',
      'torneo': 'Copa de prueba',
      'marcador_local': 88,
      'marcador_visita': 76,
    },
  ],
};

http.Response _json(Map<String, dynamic> value, {int statusCode = 200}) =>
    http.Response(
      jsonEncode(value),
      statusCode,
      headers: const {'content-type': 'application/json'},
    );
