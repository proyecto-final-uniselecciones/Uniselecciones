import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';
import 'package:sqflite/sqflite.dart' as sqflite;
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

typedef DatabasePathProvider = Future<String> Function();

/// Persistencia local versionada para la caché deportiva y la cola de check-in.
/// La caché solo acepta proyecciones permitidas; nunca almacena lesiones ni
/// datos de contacto, identificación, sangre o alergias.
class OfflineStore {
  OfflineStore({DatabaseFactory? databaseFactory, this.databasePathProvider})
    : _injectedFactory = databaseFactory;

  static const schemaVersion = 1;
  static const workspaceCacheKey = '/workspace';

  final DatabaseFactory? _injectedFactory;
  final DatabasePathProvider? databasePathProvider;
  Database? _database;

  Future<Database> get _db async {
    final existing = _database;
    if (existing != null) return existing;

    final factory = _injectedFactory ?? await _platformDatabaseFactory();
    final path = await (databasePathProvider ?? _defaultDatabasePath)();
    final opened = await factory.openDatabase(
      path,
      options: OpenDatabaseOptions(
        version: schemaVersion,
        onCreate: (database, version) async {
          await _createSchema(database);
        },
        onUpgrade: (database, oldVersion, newVersion) async {
          if (oldVersion < 1) await _createSchema(database);
        },
      ),
    );
    _database = opened;
    return opened;
  }

  Future<void> cacheResponse({
    required int userId,
    required String cacheKey,
    required Map<String, dynamic> payload,
  }) async {
    final safePayload = switch (cacheKey) {
      workspaceCacheKey => sanitizeWorkspace(payload),
      _ when _matchDetailPattern.hasMatch(cacheKey) => sanitizeMatchDetail(
        payload,
      ),
      _ => null,
    };
    if (safePayload == null) return;

    await (await _db).insert('response_cache', {
      'user_id': userId,
      'cache_key': cacheKey,
      'payload_json': jsonEncode(safePayload),
      'cached_at': DateTime.now().toUtc().toIso8601String(),
    }, conflictAlgorithm: ConflictAlgorithm.replace);
  }

  Future<CachedResponse?> readResponse({
    required int userId,
    required String cacheKey,
  }) async {
    final rows = await (await _db).query(
      'response_cache',
      columns: ['payload_json', 'cached_at'],
      where: 'user_id = ? AND cache_key = ?',
      whereArgs: [userId, cacheKey],
      limit: 1,
    );
    if (rows.isEmpty) return null;
    final row = rows.single;
    final decoded = jsonDecode(row['payload_json']! as String);
    if (decoded is! Map<String, dynamic>) return null;
    return CachedResponse(
      payload: decoded,
      cachedAt: DateTime.tryParse(row['cached_at']! as String),
    );
  }

  Future<void> recordCheckIn({
    required int userId,
    required int trainingId,
    required int playerId,
    required CheckInSyncStatus status,
    String? error,
  }) async {
    final now = DateTime.now().toUtc().toIso8601String();
    await (await _db).rawInsert(
      '''
      INSERT INTO checkin_outbox
        (user_id, training_id, player_id, status, created_at, updated_at,
         attempts, last_error)
      VALUES (?, ?, ?, ?, ?, ?, 0, ?)
      ON CONFLICT(user_id, training_id) DO UPDATE SET
        player_id = excluded.player_id,
        status = CASE
          WHEN checkin_outbox.status = 'synced' THEN 'synced'
          ELSE excluded.status
        END,
        updated_at = excluded.updated_at,
        last_error = CASE
          WHEN checkin_outbox.status = 'synced' THEN NULL
          ELSE excluded.last_error
        END
      ''',
      [userId, trainingId, playerId, status.name, now, now, error],
    );
  }

  Future<List<PendingCheckIn>> pendingCheckIns(int userId) async {
    final rows = await (await _db).query(
      'checkin_outbox',
      where: "user_id = ? AND status = 'pending'",
      whereArgs: [userId],
      orderBy: 'created_at ASC',
    );
    return rows.map(PendingCheckIn.fromRow).toList(growable: false);
  }

  Future<List<Map<String, dynamic>>> checkInStatuses(int userId) async {
    final rows = await (await _db).query(
      'checkin_outbox',
      columns: ['training_id', 'player_id', 'status', 'last_error'],
      where: 'user_id = ?',
      whereArgs: [userId],
      orderBy: 'created_at DESC',
    );
    return rows
        .map(
          (row) => <String, dynamic>{
            'id_entrenamiento': row['training_id'],
            'id_jugador': row['player_id'],
            'estado_local': row['status'],
            'error_sincronizacion': row['last_error'],
          },
        )
        .toList(growable: false);
  }

  Future<void> updateCheckInStatus({
    required int userId,
    required int trainingId,
    required CheckInSyncStatus status,
    String? error,
    bool incrementAttempts = false,
  }) async {
    await (await _db).rawUpdate(
      '''
      UPDATE checkin_outbox
         SET status = ?, last_error = ?, updated_at = ?,
             attempts = attempts + ?
       WHERE user_id = ? AND training_id = ?
      ''',
      [
        status.name,
        error,
        DateTime.now().toUtc().toIso8601String(),
        incrementAttempts ? 1 : 0,
        userId,
        trainingId,
      ],
    );
  }

  Future<void> close() async {
    final database = _database;
    _database = null;
    if (database != null) await database.close();
  }

  static Map<String, dynamic> sanitizeWorkspace(
    Map<String, dynamic> payload,
  ) => {
    if (payload['rol'] is String) 'rol': payload['rol'],
    if (payload['usuario'] is Map)
      'usuario': _pick(payload['usuario'], const {
        'id_usuario',
        'nombre_completo',
        'universidad',
      }),
    'selecciones': _pickList(payload['selecciones'], const {
      'id_seleccion',
      'nombre',
      'rama',
      'activa',
      'entrenador',
    }),
    'jugadores': _pickList(payload['jugadores'], const {
      'id_jugador',
      'id_seleccion',
      'id_usuario',
      'nombre',
      'posicion',
      'numero',
      'estado',
      'disponible',
    }),
    'entrenamientos': _pickList(payload['entrenamientos'], const {
      'id_entrenamiento',
      'id_seleccion',
      'fecha_hora',
      'tipo',
      'duracion_min',
      'seleccion',
      'sede',
    }),
    'partidos': _pickList(payload['partidos'], const {
      'id_partido',
      'id_torneo',
      'torneo',
      'temporada',
      'id_sel_local',
      'id_sel_visita',
      'id_seleccion_calendario',
      'seleccion_local',
      'seleccion_visita',
      'fecha_hora',
      'sede',
      'marcador_local',
      'marcador_visita',
      'estado',
    }),
    // Las lesiones contienen datos de salud. No pasan a almacenamiento local.
    'lesiones': <Map<String, dynamic>>[],
    'rutinas': _pickList(payload['rutinas'], const {
      'id_rutina',
      'id_jugador',
      'jugador',
      'descripcion',
      'carga',
      'fecha_inicio',
      'fecha_fin',
    }),
    'estadisticas': _pickList(payload['estadisticas'], const {
      'id_jugador',
      'jugador',
      'metrica',
      'total',
    }),
  };

  static Map<String, dynamic> sanitizeMatchDetail(
    Map<String, dynamic> payload,
  ) => {
    ..._pick(payload, const {
      'id_partido',
      'id_torneo',
      'torneo',
      'temporada',
      'id_sel_local',
      'id_sel_visita',
      'id_seleccion_calendario',
      'seleccion_local',
      'seleccion_visita',
      'fecha_hora',
      'sede',
      'marcador_local',
      'marcador_visita',
      'estado',
    }),
    'estadisticas': _pickList(payload['estadisticas'], const {
      'id_jugador',
      'jugador',
      'metrica',
      'valor',
    }),
  };

  static Map<String, dynamic> _pick(Object? value, Set<String> allowed) {
    if (value is! Map) return <String, dynamic>{};
    return {
      for (final key in allowed)
        if (value.containsKey(key)) key: value[key],
    };
  }

  static List<Map<String, dynamic>> _pickList(
    Object? value,
    Set<String> allowed,
  ) => (value as List? ?? const [])
      .whereType<Map>()
      .map((item) => _pick(item, allowed))
      .toList(growable: false);

  static final _matchDetailPattern = RegExp(r'^/workspace/partidos/\d+$');

  static Future<void> _createSchema(Database database) async {
    await database.execute('''
      CREATE TABLE response_cache (
        user_id INTEGER NOT NULL,
        cache_key TEXT NOT NULL,
        payload_json TEXT NOT NULL,
        cached_at TEXT NOT NULL,
        PRIMARY KEY (user_id, cache_key)
      )
    ''');
    await database.execute('''
      CREATE TABLE checkin_outbox (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        training_id INTEGER NOT NULL,
        player_id INTEGER NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('pending', 'synced', 'blocked')),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 0,
        last_error TEXT,
        UNIQUE (user_id, training_id)
      )
    ''');
    await database.execute('''
      CREATE INDEX checkin_outbox_pending_user
      ON checkin_outbox(user_id, status, created_at)
    ''');
  }

  static Future<DatabaseFactory> _platformDatabaseFactory() async {
    if (kIsWeb) {
      throw UnsupportedError(
        'La persistencia SQLite no está disponible en web.',
      );
    }
    if (defaultTargetPlatform == TargetPlatform.windows ||
        defaultTargetPlatform == TargetPlatform.linux ||
        defaultTargetPlatform == TargetPlatform.macOS) {
      sqfliteFfiInit();
      return databaseFactoryFfi;
    }
    return sqflite.databaseFactory;
  }

  static Future<String> _defaultDatabasePath() async {
    final directory = await getApplicationSupportDirectory();
    await directory.create(recursive: true);
    return p.join(directory.path, 'uniselecciones_offline.db');
  }
}

enum CheckInSyncStatus { pending, synced, blocked }

class CachedResponse {
  const CachedResponse({required this.payload, required this.cachedAt});

  final Map<String, dynamic> payload;
  final DateTime? cachedAt;
}

class PendingCheckIn {
  const PendingCheckIn({
    required this.userId,
    required this.trainingId,
    required this.playerId,
    required this.attempts,
  });

  final int userId;
  final int trainingId;
  final int playerId;
  final int attempts;

  factory PendingCheckIn.fromRow(Map<String, Object?> row) => PendingCheckIn(
    userId: row['user_id']! as int,
    trainingId: row['training_id']! as int,
    playerId: row['player_id']! as int,
    attempts: row['attempts']! as int,
  );
}
