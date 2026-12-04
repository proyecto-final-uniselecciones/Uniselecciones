import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';
import 'package:uniselecciones/app/offline_store.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  late Directory directory;
  late String databasePath;

  setUpAll(sqfliteFfiInit);

  setUp(() async {
    directory = await Directory.systemTemp.createTemp(
      'uniselecciones-offline-',
    );
    databasePath = '${directory.path}${Platform.pathSeparator}offline.db';
  });

  tearDown(() async {
    await directory.delete(recursive: true);
  });

  OfflineStore storeForPath() => OfflineStore(
    databaseFactory: databaseFactoryFfi,
    databasePathProvider: () async => databasePath,
  );

  test('workspace persiste y filtra datos privados y médicos', () async {
    final store = storeForPath();
    await store.cacheResponse(
      userId: 41,
      cacheKey: OfflineStore.workspaceCacheKey,
      payload: {
        'rol': 'jugador',
        'usuario': {
          'id_usuario': 41,
          'nombre_completo': 'Ana Jugadora',
          'correo': 'ana@example.test',
          'universidad': 'UAA',
        },
        'jugadores': [
          {
            'id_jugador': 77,
            'id_usuario': 41,
            'nombre': 'Ana Jugadora',
            'telefono': '4490000000',
            'tipo_sangre': 'O+',
            'alergias': 'polen',
          },
        ],
        'lesiones': [
          {
            'id_lesion': 9,
            'id_jugador': 77,
            'tipo': 'rodilla',
            'observacion': 'dato médico',
          },
        ],
        'entrenamientos': [
          {'id_entrenamiento': 123, 'tipo': 'Táctico'},
        ],
      },
    );

    await store.close();
    final reopened = storeForPath();
    final cached = await reopened.readResponse(
      userId: 41,
      cacheKey: OfflineStore.workspaceCacheKey,
    );

    expect(cached, isNotNull);
    expect(cached!.payload['entrenamientos'], hasLength(1));
    expect(cached.payload['lesiones'], isEmpty);
    expect(cached.payload['usuario'], isNot(contains('correo')));
    final player = (cached.payload['jugadores'] as List).single;
    expect(player, isNot(contains('telefono')));
    expect(player, isNot(contains('tipo_sangre')));
    expect(player, isNot(contains('alergias')));
    expect(await reopened.checkInStatuses(41), isEmpty);
    await reopened.close();
  });

  test(
    'la cola usa una clave única y conserva el estado al reiniciar',
    () async {
      final store = storeForPath();
      await store.recordCheckIn(
        userId: 41,
        trainingId: 123,
        playerId: 77,
        status: CheckInSyncStatus.pending,
      );
      await store.recordCheckIn(
        userId: 41,
        trainingId: 123,
        playerId: 77,
        status: CheckInSyncStatus.pending,
      );

      expect(await store.pendingCheckIns(41), hasLength(1));
      expect(await store.checkInStatuses(99), isEmpty);
      await store.close();

      final reopened = storeForPath();
      expect(await reopened.pendingCheckIns(41), hasLength(1));
      await reopened.updateCheckInStatus(
        userId: 41,
        trainingId: 123,
        status: CheckInSyncStatus.synced,
      );
      expect(await reopened.pendingCheckIns(41), isEmpty);
      expect(
        (await reopened.checkInStatuses(41)).single['estado_local'],
        'synced',
      );
      await reopened.close();
    },
  );
}
