import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';
import 'package:uniselecciones/app/auth_controller.dart';
import 'package:uniselecciones/app/offline_store.dart';
import 'package:uniselecciones/app/session_store.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  late Directory directory;
  late String databasePath;
  late List<OfflineStore> stores;

  setUpAll(sqfliteFfiInit);

  setUp(() async {
    directory = await Directory.systemTemp.createTemp('uniselecciones-sync-');
    databasePath = '${directory.path}${Platform.pathSeparator}offline.db';
    stores = [];
  });

  tearDown(() async {
    for (final store in stores) {
      await store.close();
    }
    await directory.delete(recursive: true);
  });

  OfflineStore storeForPath() {
    final store = OfflineStore(
      databaseFactory: databaseFactoryFfi,
      databasePathProvider: () async => databasePath,
    );
    stores.add(store);
    return store;
  }

  test(
    'cache offline, check-in pendiente y sincronización al restaurar sesión',
    () async {
      final store = storeForPath();
      final sessions = MemorySessionStore();
      final failingClient = MockClient((request) async {
        if (request.url.path == '/auth/login') return _loginResponse();
        if (request.url.path == '/workspace') return _workspaceResponse();
        if (request.url.path.endsWith('/checkin')) {
          throw http.ClientException('sin conexión', request.url);
        }
        return http.Response('{}', 404);
      });
      final firstAuth = AuthController(
        client: failingClient,
        offlineStore: store,
        sessionStore: sessions,
      );
      expect(
        await firstAuth.login(email: 'ana@example.test', password: 'clave'),
        isTrue,
      );
      await firstAuth.getAuthenticated('/workspace');
      final queued = await firstAuth.postAuthenticated(
        '/jugador/entrenamientos/123/checkin',
        const {},
      );

      expect(queued['offline_pending'], isTrue);
      expect(await store.pendingCheckIns(41), hasLength(1));
      firstAuth.dispose();
      await store.close();

      final reopenedStore = storeForPath();
      final restoredAuth = AuthController(
        client: MockClient((request) async {
          if (request.url.path == '/workspace') {
            return _json({'detail': 'sin conexión'}, statusCode: 503);
          }
          if (request.url.path.endsWith('/456/checkin')) {
            return _json({
              'detail': 'El periodo de check-in terminó.',
            }, statusCode: 409);
          }
          if (request.url.path.endsWith('/checkin')) {
            return _json({
              'id_entrenamiento': 123,
              'id_jugador': 77,
              'estado': 'presente',
            }, statusCode: 201);
          }
          return http.Response('{}', 404);
        }),
        offlineStore: reopenedStore,
        sessionStore: sessions,
      );
      await restoredAuth.restoreSession();
      expect(restoredAuth.isAuthenticated, isTrue);
      final cachedWorkspace = await restoredAuth.getAuthenticated('/workspace');
      expect(cachedWorkspace['_offline_cached'], isTrue);
      expect(cachedWorkspace['entrenamientos'], hasLength(1));
      expect(cachedWorkspace['lesiones'], isEmpty);
      expect(cachedWorkspace['checkins_locales'], hasLength(1));

      // restoreSession dispara la sincronización en segundo plano.
      for (var attempt = 0; attempt < 100; attempt++) {
        final statuses = await reopenedStore.checkInStatuses(41);
        if (statuses.single['estado_local'] == 'synced') break;
        await Future<void>.delayed(const Duration(milliseconds: 10));
      }
      expect(
        (await reopenedStore.checkInStatuses(41)).single['estado_local'],
        'synced',
      );
      await reopenedStore.recordCheckIn(
        userId: 41,
        trainingId: 456,
        playerId: 77,
        status: CheckInSyncStatus.pending,
      );
      await restoredAuth.syncPendingCheckIns();
      final blocked = (await reopenedStore.checkInStatuses(41))
          .firstWhere((item) => item['id_entrenamiento'] == 456);
      expect(blocked['estado_local'], 'blocked');
      expect(
        blocked['error_sincronizacion'],
        'El periodo de check-in terminó.',
      );
      restoredAuth.dispose();
      await reopenedStore.close();
    },
  );
}

class MemorySessionStore implements SessionStore {
  StoredSession? value;

  @override
  Future<void> save({
    required String token,
    required Map<String, dynamic> user,
  }) async {
    value = StoredSession(token: token, user: user);
  }

  @override
  Future<StoredSession?> read() async => value;

  @override
  Future<void> clear() async => value = null;
}

http.Response _loginResponse() => _json({
  'access_token': 'offline-token',
  'user': {
    'id_usuario': 41,
    'rol': 'jugador',
    'nombre_completo': 'Ana Jugadora',
    'requiere_cambio_clave': false,
  },
});

http.Response _workspaceResponse() => _json({
  'rol': 'jugador',
  'usuario': {'id_usuario': 41, 'correo': 'ana@example.test'},
  'selecciones': [
    {'id_seleccion': 7, 'nombre': 'Gallos UAA', 'rama': 'F', 'activa': true},
  ],
  'jugadores': [
    {
      'id_jugador': 77,
      'id_usuario': 41,
      'id_seleccion': 7,
      'nombre': 'Ana Jugadora',
      'telefono': '4490000000',
      'alergias': 'polen',
    },
  ],
  'entrenamientos': [
    {
      'id_entrenamiento': 123,
      'id_seleccion': 7,
      'fecha_hora': '2026-12-10T18:00:00',
      'tipo': 'Táctico',
      'duracion_min': 90,
    },
  ],
  'partidos': <Object>[],
  'lesiones': [
    {'id_jugador': 77, 'tipo': 'rodilla', 'observacion': 'dato médico'},
  ],
  'rutinas': <Object>[],
  'estadisticas': <Object>[],
});

http.Response _json(Map<String, dynamic> payload, {int statusCode = 200}) =>
    http.Response(
      jsonEncode(payload),
      statusCode,
      headers: const {'content-type': 'application/json'},
    );
