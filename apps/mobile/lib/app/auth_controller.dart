import 'dart:async';
import 'dart:convert';

import 'package:flutter/widgets.dart';
import 'package:http/http.dart' as http;

import 'offline_store.dart';
import 'session_store.dart';

class AuthController extends ChangeNotifier with WidgetsBindingObserver {
  AuthController({
    http.Client? client,
    this.offlineStore,
    this.sessionStore,
    Stream<bool>? connectivityChanges,
  }) : _client = client ?? http.Client() {
    if (connectivityChanges != null) {
      WidgetsBinding.instance.addObserver(this);
      _connectivitySubscription = connectivityChanges.listen((isConnected) {
        if (isConnected) unawaited(syncPendingCheckIns());
      });
    }
  }

  static const _apiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://127.0.0.1:8000',
  );

  final http.Client _client;
  final OfflineStore? offlineStore;
  final SessionStore? sessionStore;
  StreamSubscription<bool>? _connectivitySubscription;
  Map<String, dynamic>? _workspaceCache;
  int _offlineRevision = 0;
  bool _isSyncingCheckIns = false;
  String? _notice;
  String? _accessToken;
  Map<String, dynamic>? _user;
  List<Map<String, dynamic>> _universities = [];
  String? _universityError;
  bool _noticeIsSuccess = false;
  bool _isLoading = false;
  bool _isLoadingUniversities = false;
  bool _isCheckingDatabase = true;
  bool? _databaseConnected;

  String? get notice => _notice;
  String? get accessToken => _accessToken;
  Map<String, dynamic>? get user => _user;
  List<Map<String, dynamic>> get universities => _universities;
  String? get universityError => _universityError;
  bool get noticeIsSuccess => _noticeIsSuccess;
  bool get isLoading => _isLoading;
  bool get isLoadingUniversities => _isLoadingUniversities;
  bool get isCheckingDatabase => _isCheckingDatabase;
  bool? get databaseConnected => _databaseConnected;
  bool get isAuthenticated => _accessToken != null && _user != null;
  bool get requiresPasswordChange => _user?['requiere_cambio_clave'] == true;
  int get offlineRevision => _offlineRevision;

  String get firstName {
    final name = (_user?['nombre_completo'] as String? ?? '').trim();
    return name.isEmpty ? 'usuario' : name.split(RegExp(r'\s+')).first;
  }

  String get roleLabel => _roleLabel(_user?['rol'] as String?);
  String get universityName => _user?['universidad'] as String? ?? '';

  /// Restaura exclusivamente el JWT y el perfil mínimo del almacén seguro.
  /// No conserva ni recupera contraseñas.
  Future<void> restoreSession() async {
    final store = sessionStore;
    if (store == null) return;
    try {
      final session = await store.read();
      if (session == null) return;
      _accessToken = session.token;
      _user = session.user;
      if (isAuthenticated) unawaited(syncPendingCheckIns());
    } on Exception {
      _accessToken = null;
      _user = null;
    }
  }

  Future<void> checkDatabaseConnection() async {
    _isCheckingDatabase = true;
    notifyListeners();

    try {
      final response = await _client
          .get(Uri.parse('$_apiBaseUrl/health'))
          .timeout(const Duration(seconds: 5));
      final payload = _decodeJson(response.body);
      _databaseConnected =
          response.statusCode == 200 && payload?['database'] == 'connected';
    } on Exception {
      _databaseConnected = false;
    } finally {
      _isCheckingDatabase = false;
      notifyListeners();
    }
  }

  Future<void> loadUniversities() async {
    if (_universities.isNotEmpty || _isLoadingUniversities) return;
    _isLoadingUniversities = true;
    _universityError = null;
    notifyListeners();

    try {
      final response = await _client
          .get(Uri.parse('$_apiBaseUrl/universidades'))
          .timeout(const Duration(seconds: 10));
      if (response.statusCode != 200) {
        _universityError = 'No se pudo cargar el catálogo de universidades.';
        return;
      }

      final decoded = jsonDecode(response.body);
      if (decoded is! List) {
        _universityError = 'La API devolvió un catálogo inválido.';
        return;
      }
      _universities = decoded.whereType<Map<String, dynamic>>().toList(
        growable: false,
      );
      if (_universities.isEmpty) {
        _universityError = 'Aún no hay universidades en el catálogo.';
      }
    } on Exception {
      _universityError =
          'No se pudo conectar con el catálogo de universidades.';
    } finally {
      _isLoadingUniversities = false;
      notifyListeners();
    }
  }

  Future<bool> login({required String email, required String password}) {
    return _sendAuth(
      path: '/auth/login',
      body: {'email': email.trim(), 'password': password},
    );
  }

  Future<bool> register({
    required String name,
    required String email,
    required String password,
    required int universityId,
  }) {
    return _sendAuth(
      path: '/auth/register',
      body: {
        'nombre_completo': name.trim(),
        'email': email.trim(),
        'password': password,
        'id_univ': universityId,
        'rol': 'institucion',
      },
    );
  }

  Future<Map<String, dynamic>> getAuthenticated(String path) async {
    final userId = _currentUserId;
    try {
      final response = await _client
          .get(Uri.parse('$_apiBaseUrl$path'), headers: _authorizationHeaders)
          .timeout(const Duration(seconds: 15));
      final payload = _readAuthenticatedResponse(response);
      final store = offlineStore;
      if (store != null && userId != null && _isCacheablePath(path)) {
        try {
          await store.cacheResponse(
            userId: userId,
            cacheKey: path,
            payload: payload,
          );
          if (path == OfflineStore.workspaceCacheKey) {
            _workspaceCache = OfflineStore.sanitizeWorkspace(payload);
          }
        } on Exception {
          // La API en línea debe seguir funcionando aunque falle el disco local.
        }
      }
      return await _withCheckInStatuses(payload, userId);
    } on Exception catch (error) {
      if (!_isTransient(error) || userId == null || !_isCacheablePath(path)) {
        rethrow;
      }
      final store = offlineStore;
      if (store == null) rethrow;
      final cached = await store.readResponse(userId: userId, cacheKey: path);
      if (cached == null) rethrow;
      final result = <String, dynamic>{
        ...cached.payload,
        '_offline_cached': true,
        '_offline_cached_at': cached.cachedAt?.toIso8601String(),
        '_offline_medical_omitted': path == OfflineStore.workspaceCacheKey,
      };
      if (path == OfflineStore.workspaceCacheKey) {
        _workspaceCache = cached.payload;
      }
      return await _withCheckInStatuses(result, userId);
    }
  }

  Future<Map<String, dynamic>> postAuthenticated(
    String path,
    Map<String, dynamic> body,
  ) async {
    if (_checkInPath.hasMatch(path)) {
      return _postCheckIn(path);
    }
    final response = await _client
        .post(
          Uri.parse('$_apiBaseUrl$path'),
          headers: _authorizationHeaders,
          body: jsonEncode(body),
        )
        .timeout(const Duration(seconds: 20));
    return _readAuthenticatedResponse(response);
  }

  Future<Map<String, dynamic>> patchAuthenticated(
    String path,
    Map<String, dynamic> body,
  ) async {
    final response = await _client
        .patch(
          Uri.parse('$_apiBaseUrl$path'),
          headers: _authorizationHeaders,
          body: jsonEncode(body),
        )
        .timeout(const Duration(seconds: 15));
    return _readAuthenticatedResponse(response);
  }

  Future<Map<String, dynamic>> putAuthenticated(
    String path,
    Map<String, dynamic> body,
  ) async {
    final response = await _client
        .put(
          Uri.parse('$_apiBaseUrl$path'),
          headers: _authorizationHeaders,
          body: jsonEncode(body),
        )
        .timeout(const Duration(seconds: 20));
    return _readAuthenticatedResponse(response);
  }

  Future<void> changePassword({
    required String currentPassword,
    required String newPassword,
  }) async {
    await postAuthenticated('/auth/change-password', {
      'clave_actual': currentPassword,
      'clave_nueva': newPassword,
    });
    final user = _user;
    if (user != null) {
      _user = {...user, 'requiere_cambio_clave': false};
      await _persistSession();
      notifyListeners();
    }
  }

  /// Reintenta la cola del usuario autenticado. El endpoint de check-in del API
  /// usa una clave única por entrenamiento y jugador, así que repetir la misma
  /// operación no crea asistencias duplicadas.
  Future<void> syncPendingCheckIns() async {
    final store = offlineStore;
    final userId = _currentUserId;
    if (!isAuthenticated ||
        store == null ||
        userId == null ||
        _isSyncingCheckIns) {
      return;
    }
    _isSyncingCheckIns = true;
    try {
      final pending = await store.pendingCheckIns(userId);
      for (final checkIn in pending) {
        try {
          final response = await _client
              .post(
                Uri.parse(
                  '$_apiBaseUrl/jugador/entrenamientos/${checkIn.trainingId}/checkin',
                ),
                headers: _authorizationHeaders,
                body: jsonEncode(const <String, dynamic>{}),
              )
              .timeout(const Duration(seconds: 20));
          final payload = _readAuthenticatedResponse(response);
          if (_asInt(payload['id_entrenamiento']) != checkIn.trainingId ||
              _asInt(payload['id_jugador']) != checkIn.playerId) {
            await store.updateCheckInStatus(
              userId: userId,
              trainingId: checkIn.trainingId,
              status: CheckInSyncStatus.blocked,
              error: 'La API respondió con una asistencia distinta.',
              incrementAttempts: true,
            );
            _notifyOfflineChange();
            continue;
          }
          await store.updateCheckInStatus(
            userId: userId,
            trainingId: checkIn.trainingId,
            status: CheckInSyncStatus.synced,
            incrementAttempts: true,
          );
          _notifyOfflineChange();
        } on ApiRequestException catch (error) {
          final permanentFailure =
              error.statusCode != null &&
              error.statusCode! >= 400 &&
              error.statusCode! < 500 &&
              error.statusCode != 401 &&
              error.statusCode != 403;
          await store.updateCheckInStatus(
            userId: userId,
            trainingId: checkIn.trainingId,
            status: permanentFailure
                ? CheckInSyncStatus.blocked
                : CheckInSyncStatus.pending,
            error: error.message,
            incrementAttempts: true,
          );
          _notifyOfflineChange();
          if (!permanentFailure) break;
        } on Exception catch (error) {
          await store.updateCheckInStatus(
            userId: userId,
            trainingId: checkIn.trainingId,
            status: CheckInSyncStatus.pending,
            error: _networkError(error),
            incrementAttempts: true,
          );
          _notifyOfflineChange();
          break;
        }
      }
    } on Exception {
      // Un problema del almacenamiento local no debe cerrar la sesión.
    } finally {
      _isSyncingCheckIns = false;
    }
  }

  Map<String, String> get _authorizationHeaders {
    final token = _accessToken;
    if (token == null) {
      throw const ApiRequestException('Inicia sesión primero.');
    }
    return {
      'Content-Type': 'application/json',
      'Authorization': 'Bearer $token',
    };
  }

  Map<String, dynamic> _readAuthenticatedResponse(http.Response response) {
    final payload = _decodeJson(response.body);
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw ApiRequestException(
        _detailMessage(payload) ??
            'La API no pudo completar la solicitud (${response.statusCode}).',
        statusCode: response.statusCode,
      );
    }
    return payload ?? <String, dynamic>{};
  }

  Future<bool> _sendAuth({
    required String path,
    required Map<String, dynamic> body,
  }) async {
    _isLoading = true;
    _notice = null;
    _noticeIsSuccess = false;
    notifyListeners();

    try {
      final response = await _client
          .post(
            Uri.parse('$_apiBaseUrl$path'),
            headers: const {'Content-Type': 'application/json'},
            body: jsonEncode(body),
          )
          .timeout(const Duration(seconds: 15));
      final payload = _decodeJson(response.body);

      if ((response.statusCode == 200 || response.statusCode == 201) &&
          payload != null) {
        _accessToken = payload['access_token'] as String?;
        _user = payload['user'] as Map<String, dynamic>?;
        await _persistSession();
        _databaseConnected = true;
        _noticeIsSuccess = true;
        _notice = path.endsWith('/register')
            ? payload['message'] as String? ??
                  'Cuenta creada. ¡Bienvenido, $firstName!'
            : 'Inicio de sesión correcto. ¡Hola, $firstName!';
        if (isAuthenticated) unawaited(syncPendingCheckIns());
        return true;
      }

      _accessToken = null;
      _user = null;
      if (response.statusCode == 401) {
        _notice = 'Correo o contraseña incorrectos.';
      } else if (response.statusCode == 403) {
        _notice = _detailMessage(payload) ?? 'Esta cuenta está desactivada.';
      } else if (response.statusCode == 409) {
        _notice = 'Ya existe una cuenta con ese correo.';
      } else if (response.statusCode == 422) {
        _notice =
            _detailMessage(payload) ??
            'Revisa los datos del formulario e inténtalo de nuevo.';
      } else if (response.statusCode == 503) {
        _databaseConnected = false;
        _notice = 'La API no pudo consultar la base de datos.';
      } else {
        _notice = 'No se pudo completar la solicitud. Inténtalo de nuevo.';
      }
    } on TimeoutException {
      _accessToken = null;
      _databaseConnected = false;
      _notice = 'La conexión con la API tardó demasiado.';
    } on Exception {
      _accessToken = null;
      _databaseConnected = false;
      _notice = 'No se pudo conectar con la API. Comprueba que esté iniciada.';
    } finally {
      _isLoading = false;
      notifyListeners();
    }
    return false;
  }

  void logout() {
    _accessToken = null;
    _user = null;
    unawaited(sessionStore?.clear());
    clearNotice();
    notifyListeners();
  }

  void clearNotice() {
    if (_notice == null && !_noticeIsSuccess) return;
    _notice = null;
    _noticeIsSuccess = false;
    notifyListeners();
  }

  @override
  void dispose() {
    unawaited(_connectivitySubscription?.cancel());
    if (_connectivitySubscription != null) {
      WidgetsBinding.instance.removeObserver(this);
    }
    _client.close();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      unawaited(syncPendingCheckIns());
    }
  }

  Future<Map<String, dynamic>> _postCheckIn(String path) async {
    final match = _checkInPath.firstMatch(path)!;
    final trainingId = int.parse(match.group(1)!);
    final userId = _currentUserId;
    try {
      final response = await _client
          .post(
            Uri.parse('$_apiBaseUrl$path'),
            headers: _authorizationHeaders,
            body: jsonEncode(const <String, dynamic>{}),
          )
          .timeout(const Duration(seconds: 20));
      final payload = _readAuthenticatedResponse(response);
      final playerId = _asInt(payload['id_jugador']);
      if (_asInt(payload['id_entrenamiento']) != trainingId ||
          playerId == null) {
        throw const ApiRequestException(
          'La API no confirmó el entrenamiento y jugador seleccionados.',
        );
      }
      if (userId != null && offlineStore != null) {
        try {
          await offlineStore!.recordCheckIn(
            userId: userId,
            trainingId: trainingId,
            playerId: playerId,
            status: CheckInSyncStatus.synced,
          );
          _notifyOfflineChange();
        } on Exception {
          // El servidor confirmó la asistencia; un fallo local no la revierte.
        }
      }
      return payload;
    } on TimeoutException {
      final queued = await _queueCheckInIfPossible(userId, trainingId);
      if (queued != null) return queued;
      throw const ApiRequestException(
        'La solicitud tardó demasiado. Comprueba tu conexión e inténtalo de nuevo.',
      );
    } on http.ClientException catch (error) {
      final queued = await _queueCheckInIfPossible(userId, trainingId);
      if (queued != null) return queued;
      throw ApiRequestException(_networkError(error));
    } on ApiRequestException catch (error) {
      if (error.statusCode != null && error.statusCode! >= 500) {
        final queued = await _queueCheckInIfPossible(userId, trainingId);
        if (queued != null) return queued;
      }
      rethrow;
    }
  }

  Future<Map<String, dynamic>?> _queueCheckInIfPossible(
    int? userId,
    int trainingId,
  ) async {
    final store = offlineStore;
    if (store == null || userId == null || _user?['rol'] != 'jugador') {
      return null;
    }
    final workspace =
        _workspaceCache ??
        (await store.readResponse(
          userId: userId,
          cacheKey: OfflineStore.workspaceCacheKey,
        ))?.payload;
    if (workspace == null) return null;
    final trainingExists = (workspace['entrenamientos'] as List? ?? const [])
        .whereType<Map>()
        .any((training) => _asInt(training['id_entrenamiento']) == trainingId);
    if (!trainingExists) return null;
    final user = _user!;
    final players = (workspace['jugadores'] as List? ?? const [])
        .whereType<Map>()
        .toList(growable: false);
    Map? player;
    for (final item in players) {
      if (_asInt(item['id_usuario']) == _asInt(user['id_usuario'])) {
        player = item;
        break;
      }
    }
    final playerId = _asInt(player?['id_jugador']);
    if (playerId == null) return null;

    await store.recordCheckIn(
      userId: userId,
      trainingId: trainingId,
      playerId: playerId,
      status: CheckInSyncStatus.pending,
    );
    _notifyOfflineChange();
    return {
      'id_entrenamiento': trainingId,
      'id_jugador': playerId,
      'estado': 'pendiente',
      'offline_pending': true,
    };
  }

  Future<Map<String, dynamic>> _withCheckInStatuses(
    Map<String, dynamic> payload,
    int? userId,
  ) async {
    final store = offlineStore;
    if (store == null || userId == null) return payload;
    try {
      final statuses = await store.checkInStatuses(userId);
      final result = <String, dynamic>{
        ...payload,
        'checkins_locales': statuses,
      };
      if (payload['_offline_cached'] == true) {
        return {...result, '_offline_medical_omitted': true};
      }
      return result;
    } on Exception {
      return payload;
    }
  }

  Future<void> _persistSession() async {
    final token = _accessToken;
    final user = _user;
    if (token == null || user == null) return;
    try {
      await sessionStore?.save(token: token, user: user);
    } on Exception {
      // Una falla del almacén seguro no invalida la sesión en memoria.
    }
  }

  void _notifyOfflineChange() {
    _offlineRevision++;
    notifyListeners();
  }

  int? get _currentUserId => _asInt(_user?['id_usuario']);

  bool _isCacheablePath(String path) =>
      path == OfflineStore.workspaceCacheKey ||
      RegExp(r'^/workspace/partidos/\d+$').hasMatch(path);

  bool _isTransient(Object error) =>
      error is TimeoutException ||
      error is http.ClientException ||
      (error is ApiRequestException &&
          error.statusCode != null &&
          error.statusCode! >= 500);

  String _networkError(Object error) => error is TimeoutException
      ? 'La solicitud tardó demasiado.'
      : 'No se pudo conectar con la API. Comprueba tu conexión e inténtalo de nuevo.';

  static final _checkInPath = RegExp(
    r'^/jugador/entrenamientos/(\d+)/checkin$',
  );

  static int? _asInt(Object? value) =>
      value is int ? value : int.tryParse('$value');

  Map<String, dynamic>? _decodeJson(String body) {
    try {
      final value = jsonDecode(body);
      return value is Map<String, dynamic> ? value : null;
    } on FormatException {
      return null;
    }
  }

  String? _detailMessage(Map<String, dynamic>? payload) {
    final detail = payload?['detail'];
    return detail is String ? detail : null;
  }

  String _roleLabel(String? role) => switch (role) {
    'institucion' => 'Institución',
    'entrenador' => 'Entrenador',
    'jugador' => 'Jugador',
    _ => 'Cuenta',
  };
}

class ApiRequestException implements Exception {
  const ApiRequestException(this.message, {this.statusCode});

  final String message;
  final int? statusCode;

  @override
  String toString() => message;
}
