import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../../app/auth_controller.dart';
import '../../../app/offline_notice.dart';
import '../../../app/theme.dart';
import 'dashboard_components.dart';
import 'checkin_qr.dart';

class RoleWorkspaceScreen extends StatefulWidget {
  const RoleWorkspaceScreen({
    required this.role,
    this.checkInQrCameraBuilder,
    super.key,
  });

  final String role;

  @visibleForTesting
  final CheckInQrCameraBuilder? checkInQrCameraBuilder;

  @override
  State<RoleWorkspaceScreen> createState() => _RoleWorkspaceScreenState();
}

class _RoleWorkspaceScreenState extends State<RoleWorkspaceScreen> {
  late Future<Map<String, dynamic>> _workspace;
  Future<Map<String, dynamic>>? _institutionAnalytics;
  bool _showInstitutionAnalytics = false;
  final Set<int> _checkInsInProgress = {};
  final Set<int> _registeredCheckIns = {};
  final Map<int, String> _checkInErrors = {};
  AuthController? _listenedAuth;
  int _lastOfflineRevision = 0;

  @override
  void initState() {
    super.initState();
    _workspace = context.read<AuthController>().getAuthenticated('/workspace');
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final auth = context.read<AuthController>();
    if (identical(auth, _listenedAuth)) return;
    _listenedAuth?.removeListener(_handleOfflineChange);
    _listenedAuth = auth;
    _lastOfflineRevision = auth.offlineRevision;
    auth.addListener(_handleOfflineChange);
  }

  void _handleOfflineChange() {
    final auth = _listenedAuth;
    if (!mounted ||
        auth == null ||
        auth.offlineRevision == _lastOfflineRevision) {
      return;
    }
    _lastOfflineRevision = auth.offlineRevision;
    _reload();
  }

  @override
  void dispose() {
    _listenedAuth?.removeListener(_handleOfflineChange);
    super.dispose();
  }

  void _reload() {
    setState(() {
      _workspace = context.read<AuthController>().getAuthenticated(
        '/workspace',
      );
      if (widget.role == 'institucion' && _showInstitutionAnalytics) {
        _institutionAnalytics = context.read<AuthController>().getAuthenticated(
          '/institucion/analitica',
        );
      }
    });
  }

  void _reloadAnalytics() {
    _reload();
  }

  Future<void> _openAndRefresh(String route) async {
    await context.push(route);
    if (!mounted) return;
    _reload();
  }

  void _toggleInstitutionAnalytics() {
    setState(() {
      _showInstitutionAnalytics = !_showInstitutionAnalytics;
      if (_showInstitutionAnalytics && _institutionAnalytics == null) {
        _institutionAnalytics = context.read<AuthController>().getAuthenticated(
          '/institucion/analitica',
        );
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthController>();
    final isInstitution = widget.role == 'institucion';
    final isCoach = widget.role == 'entrenador';
    final title = isInstitution
        ? 'Institución'
        : isCoach
        ? 'Entrenador'
        : 'Jugador';
    final color = isInstitution
        ? UniRoleAccent.institucion
        : isCoach
        ? UniRoleAccent.entrenador
        : UniRoleAccent.jugador;
    return RoleDashboardShell(
      roleTitle: title,
      roleDescription: isInstitution
          ? 'Administra las selecciones y las cuentas de tu universidad.'
          : isCoach
          ? 'Consulta tu plantilla, entrenamientos, partidos y disponibilidad.'
          : 'Consulta tu perfil deportivo, calendario y seguimiento personal.',
      icon: isInstitution
          ? Icons.account_balance
          : isCoach
          ? Icons.sports
          : Icons.sports_basketball,
      accentColor: color,
      child: FutureBuilder<Map<String, dynamic>>(
        future: _workspace,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const Padding(
              padding: EdgeInsets.symmetric(vertical: 100),
              child: Center(child: CircularProgressIndicator()),
            );
          }
          if (snapshot.hasError) {
            final message = snapshot.error is ApiRequestException
                ? (snapshot.error as ApiRequestException).message
                : 'No se pudo cargar el panel. Comprueba la conexión con la API.';
            return Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (isInstitution) ...[
                  FilledButton.icon(
                    onPressed: () => _openAndRefresh('/institution-management'),
                    icon: const Icon(Icons.manage_accounts_outlined),
                    label: const Text('REGISTRAR ENTRENADOR O JUGADOR'),
                  ),
                  const SizedBox(height: 14),
                ],
                _ErrorPanel(message: message, onRetry: _reload),
              ],
            );
          }
          final data = snapshot.data ?? const <String, dynamic>{};
          return _content(context, data, auth, color, isInstitution, isCoach);
        },
      ),
    );
  }

  Widget _content(
    BuildContext context,
    Map<String, dynamic> data,
    AuthController auth,
    Color accent,
    bool isInstitution,
    bool isCoach,
  ) {
    final isOfflineCache = data['_offline_cached'] == true;
    final selections = _maps(data['selecciones']);
    final players = _maps(data['jugadores']);
    final trainings = _maps(data['entrenamientos']);
    final matches = _maps(data['partidos']);
    final injuries = _maps(data['lesiones']);
    final routines = _maps(data['rutinas']);
    final statistics = _maps(data['estadisticas']);
    final localCheckIns = {
      for (final item in _maps(data['checkins_locales']))
        if (_identifier(item['id_entrenamiento']) != null)
          _identifier(item['id_entrenamiento'])!: item,
    };
    final activePlayers = players.where((p) => p['estado'] == 'activo').length;
    final playerId = players.isEmpty
        ? null
        : _identifier(players.first['id_jugador']);
    final nextTraining = trainings.isEmpty ? null : trainings.first;
    final nextMatch = _nextMatch(matches);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (isOfflineCache) const OfflineNotice(),
        Row(
          children: [
            Expanded(
              child: Text(
                isInstitution
                    ? 'Resumen de la universidad'
                    : isCoach
                    ? 'Resumen de la selección'
                    : 'Mi temporada',
                style: Theme.of(context).textTheme.headlineSmall,
              ),
            ),
            IconButton(
              tooltip: 'Actualizar datos',
              onPressed: _reload,
              icon: const Icon(Icons.refresh),
            ),
          ],
        ),
        const SizedBox(height: 16),
        if (isInstitution) ...[
          DashboardGrid(
            children: [
              _MetricCard(
                icon: Icons.groups,
                label: 'Selecciones',
                value: '${selections.length}',
                accent: accent,
              ),
              _MetricCard(
                icon: Icons.person,
                label: 'Jugadores activos',
                value: '$activePlayers',
                accent: accent,
              ),
              _MetricCard(
                icon: Icons.event,
                label: 'Próximos partidos',
                value:
                    '${matches.where((m) => m['estado'] == 'programado').length}',
                accent: accent,
              ),
            ],
          ),
          const SizedBox(height: 14),
          FilledButton.icon(
            onPressed: () => _openAndRefresh('/institution-management'),
            icon: const Icon(Icons.manage_accounts_outlined),
            label: const Text('ADMINISTRAR EQUIPOS Y CUENTAS'),
          ),
          const SizedBox(height: 10),
          OutlinedButton.icon(
            onPressed: _toggleInstitutionAnalytics,
            icon: Icon(
              _showInstitutionAnalytics ? Icons.expand_less : Icons.query_stats,
            ),
            label: const Text('ANÁLISIS INSTITUCIONAL'),
          ),
          if (_showInstitutionAnalytics) ...[
            const SizedBox(height: 18),
            _institutionAnalyticsSection(accent),
          ],
          const SizedBox(height: 26),
          _section('Mis selecciones', Icons.sports_basketball, accent),
          const SizedBox(height: 10),
          if (selections.isEmpty)
            const _EmptyPanel(
              message: 'Aún no hay selecciones. Crea un entrenador para iniciar una.',
            )
          else
            _institutionSelectionGrid(selections, players, accent),
          const SizedBox(height: 26),
          _section(
            'Calendario de partidos',
            Icons.emoji_events_outlined,
            accent,
          ),
          const SizedBox(height: 10),
          _institutionMatchGroups(context, selections, matches, accent),
          const SizedBox(height: 4),
          _calendarButton(context, accent),
        ] else if (isCoach) ...[
          DashboardGrid(
            children: [
              _MetricCard(
                icon: Icons.groups,
                label: 'Jugadores',
                value: '$activePlayers',
                accent: accent,
              ),
              _MetricCard(
                icon: Icons.healing_outlined,
                label: 'Lesiones activas',
                value: '${injuries.length}',
                accent: accent,
              ),
              _MetricCard(
                icon: Icons.fitness_center,
                label: 'Rutinas vigentes',
                value: '${routines.length}',
                accent: accent,
              ),
            ],
          ),
          const SizedBox(height: 14),
          FilledButton.icon(
            onPressed: () => _openAndRefresh('/coach-management'),
            icon: const Icon(Icons.tune),
            label: const Text('GESTIONAR ENTRENAMIENTOS Y PLANTILLA'),
          ),
          const SizedBox(height: 26),
          _section('Mi selección', Icons.groups_2_outlined, accent),
          const SizedBox(height: 10),
          if (selections.isEmpty)
            const _EmptyPanel(
              message: 'La institución aún no te asigna una selección.',
            )
          else
            ...selections.map(
              (selection) => _DataCard(
                icon: Icons.sports_basketball,
                accent: accent,
                title: selection['nombre'] as String? ?? 'Selección',
                subtitle:
                    '${selection['rama'] == 'F' ? 'Femenil' : 'Varonil'} · ${auth.universityName}',
                trailing: selection['activa'] == true ? 'Activa' : 'Inactiva',
              ),
            ),
          const SizedBox(height: 26),
          _section(
            'Disponibilidad de la plantilla',
            Icons.health_and_safety_outlined,
            accent,
          ),
          const SizedBox(height: 10),
          if (players.isEmpty)
            const _EmptyPanel(
              message: 'La plantilla aparecerá cuando la institución registre jugadores.',
            )
          else
            ...players.map(
              (player) => _playerCard(
                player,
                injuries,
                accent,
                showPrivate: !isOfflineCache,
              ),
            ),
          if (isOfflineCache && data['_offline_medical_omitted'] == true) ...[
            const SizedBox(height: 8),
            const _EmptyPanel(
              message:
                  'La información médica y las lesiones requieren conexión; '
                  'no se almacena en el dispositivo.',
            ),
          ],
          const SizedBox(height: 26),
          _section('Próximo entrenamiento', Icons.event_available, accent),
          const SizedBox(height: 10),
          if (nextTraining == null)
            const _EmptyPanel(message: 'No hay entrenamientos programados.')
          else
            _trainingCard(nextTraining, accent),
          const SizedBox(height: 26),
          _section('Partidos', Icons.sports_basketball, accent),
          const SizedBox(height: 10),
          _matchList(context, matches, accent),
          const SizedBox(height: 4),
          _calendarButton(context, accent),
        ] else ...[
          if (players.isEmpty)
            const _EmptyPanel(
              message: 'La institución aún no te registra en una selección.',
            )
          else ...[
            _playerIdentity(players.first, auth, accent),
            const SizedBox(height: 20),
            DashboardGrid(
              children: [
                _MetricCard(
                  icon: Icons.event,
                  label: 'Próximos partidos',
                  value:
                      '${matches.where((m) => m['estado'] == 'programado').length}',
                  accent: accent,
                ),
                _MetricCard(
                  icon: Icons.fitness_center,
                  label: 'Rutinas vigentes',
                  value: '${routines.length}',
                  accent: accent,
                ),
                _MetricCard(
                  icon: Icons.healing_outlined,
                  label: 'Disponibilidad',
                  value: players.first['disponible'] == true
                      ? 'Disponible'
                      : 'En revisión',
                  accent: accent,
                ),
              ],
            ),
            const SizedBox(height: 26),
            _section('Siguiente partido', Icons.emoji_events_outlined, accent),
            const SizedBox(height: 10),
            if (nextMatch == null)
              const _EmptyPanel(
                message:
                    'Todavía no hay un partido programado para tu selección.',
              )
            else
              _matchCard(context, nextMatch, accent),
            const SizedBox(height: 4),
            _calendarButton(context, accent),
            const SizedBox(height: 26),
            _section('Entrenamientos próximos', Icons.event_available, accent),
            const SizedBox(height: 10),
            if (trainings.isEmpty)
              const _EmptyPanel(message: 'No hay entrenamientos programados.')
            else ...[
              Align(
                alignment: Alignment.centerRight,
                child: OutlinedButton.icon(
                  key: const ValueKey('scan-check-in-qr'),
                  onPressed: playerId == null
                      ? null
                      : () => _scanCheckInQr(trainings, playerId),
                  icon: const Icon(Icons.qr_code_scanner),
                  label: const Text('Escanear QR de asistencia'),
                ),
              ),
              const SizedBox(height: 10),
              ...trainings.map(
                (training) => _playerTrainingCard(
                  training,
                  accent,
                  playerId,
                  localCheckIns[_identifier(training['id_entrenamiento'])],
                ),
              ),
            ],
            const SizedBox(height: 26),
            _section('Mis rutinas', Icons.fitness_center, accent),
            const SizedBox(height: 10),
            if (routines.isEmpty)
              const _EmptyPanel(
                message: 'Tu coach aún no te asigna una rutina.',
              )
            else
              ...routines.map((routine) => _routineCard(routine, accent)),
            const SizedBox(height: 26),
            _section('Mis estadísticas', Icons.query_stats, accent),
            const SizedBox(height: 10),
            if (statistics.isEmpty)
              const _EmptyPanel(
                message:
                    'Tus estadísticas aparecerán cuando se registren partidos.',
              )
            else
              _statisticsCard(statistics, accent),
            const SizedBox(height: 26),
            _section(
              'Mi situación actual',
              Icons.medical_information_outlined,
              accent,
            ),
            const SizedBox(height: 10),
            if (isOfflineCache && data['_offline_medical_omitted'] == true)
              const _EmptyPanel(
                message:
                    'La información médica requiere conexión y no se '
                    'almacena en el dispositivo.',
              )
            else if (injuries.isEmpty)
              const _EmptyPanel(message: 'No hay lesiones activas registradas.')
            else
              ...injuries.map(
                (injury) => _injuryCard(injury, accent, showPrivate: false),
              ),
          ],
        ],
      ],
    );
  }

  Widget _institutionAnalyticsSection(Color accent) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                'Fuente: PostgreSQL · estadísticas y marcadores de partidos '
                'finalizados.',
                style: Theme.of(context).textTheme.bodySmall
                    ?.copyWith(color: UniColors.inkSoft),
              ),
            ),
            UniTag('POSTGRESQL', color: accent, icon: Icons.storage_outlined),
            IconButton(
              tooltip: 'Actualizar gráficas',
              onPressed: _reloadAnalytics,
              icon: const Icon(Icons.refresh),
            ),
          ],
        ),
        const SizedBox(height: 12),
        if (_institutionAnalytics == null)
          const _EmptyPanel(message: 'No se pudieron preparar las gráficas.')
        else
          FutureBuilder<Map<String, dynamic>>(
            future: _institutionAnalytics,
            builder: (context, snapshot) {
              if (snapshot.connectionState == ConnectionState.waiting) {
                return const Padding(
                  padding: EdgeInsets.symmetric(vertical: 28),
                  child: Center(child: CircularProgressIndicator()),
                );
              }
              if (snapshot.hasError) {
                final message = snapshot.error is ApiRequestException
                    ? (snapshot.error as ApiRequestException).message
                    : 'No se pudo cargar la analítica de PostgreSQL.';
                return _ErrorPanel(message: message, onRetry: _reloadAnalytics);
              }

              final payload = snapshot.data ?? const <String, dynamic>{};
              final charts = _maps(payload['graficas']);
              if (charts.isEmpty) {
                return const _EmptyPanel(
                  message: 'No hay gráficas disponibles para esta institución.',
                );
              }
              return Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    payload['fuente'] as String? ?? 'Fuente: PostgreSQL.',
                    style: Theme.of(context).textTheme.labelSmall
                        ?.copyWith(color: UniColors.inkSoft),
                  ),
                  const SizedBox(height: 12),
                  DashboardGrid(
                    minItemWidth: 520,
                    children: charts
                        .map((chart) => _AnalyticsChartCard(chart: chart))
                        .toList(),
                  ),
                ],
              );
            },
          ),
      ],
    );
  }

  Widget _playerIdentity(
    Map<String, dynamic> player,
    AuthController auth,
    Color accent,
  ) => _DataCard(
    icon: Icons.person,
    accent: accent,
    title: player['nombre'] as String? ?? auth.firstName,
    subtitle:
        '${player['numero'] == null ? 'Sin dorsal' : 'Dorsal ${player['numero']}'} · '
        '${_labelPosition(player['posicion'])} · ${auth.universityName}',
    trailing: player['disponible'] == true ? 'Disponible' : 'No disponible',
  );

  Widget _playerCard(
    Map<String, dynamic> player,
    List<Map<String, dynamic>> injuries,
    Color accent, {
    required bool showPrivate,
  }) {
    final injury = injuries
        .where((item) => item['id_jugador'] == player['id_jugador'])
        .firstOrNull;
    final availability = player['estado'] != 'activo'
        ? 'Inactivo'
        : player['disponible'] == true
        ? 'Disponible'
        : injury == null
        ? 'No disponible'
        : '${injury['tipo']} · ${injury['dias_restantes']} días';
    final privateInfo = showPrivate
        ? [
            player['telefono'],
            player['tipo_sangre'],
            player['alergias'],
          ].whereType<String>().where((value) => value.isNotEmpty).join(' · ')
        : '';
    return _DataCard(
      icon: Icons.person_outline,
      accent: accent,
      title: '#${player['numero']} ${player['nombre']}',
      subtitle: [
        _labelPosition(player['posicion']),
        availability,
        if (privateInfo.isNotEmpty) privateInfo,
      ].join(' · '),
      trailing: availability,
    );
  }

  Widget _trainingCard(
    Map<String, dynamic> training,
    Color accent,
  ) => _DataCard(
    icon: Icons.event_available,
    accent: accent,
    title: training['tipo'] as String? ?? 'Entrenamiento',
    subtitle:
        '${_formatDate(training['fecha_hora'])} · ${training['duracion_min']} min · '
        '${training['sede'] ?? 'Sede por confirmar'}',
    trailing: training['seleccion'] as String? ?? '',
  );

  Widget _playerTrainingCard(
    Map<String, dynamic> training,
    Color accent,
    int? playerId,
    Map<String, dynamic>? localCheckIn,
  ) {
    final trainingId = _identifier(training['id_entrenamiento']);
    final isInProgress =
        trainingId != null && _checkInsInProgress.contains(trainingId);
    final localStatus = localCheckIn?['estado_local'] as String?;
    final isPendingSync = localStatus == 'pending';
    final isRegistered =
        trainingId != null &&
        (_registeredCheckIns.contains(trainingId) ||
            isPendingSync ||
            localStatus == 'synced');
    final persistedError = localCheckIn?['error_sincronizacion'] as String?;
    final error = trainingId == null
        ? null
        : _checkInErrors[trainingId] ?? persistedError;
    final duration = training['duracion_min'];
    final selection = training['seleccion'] as String? ?? 'Selección';

    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: UniPanelCard(
        title: training['tipo'] as String? ?? 'Entrenamiento',
        icon: Icons.event_available,
        accent: accent,
        trailing: UniTag(selection, color: accent),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              '${_formatDate(training['fecha_hora'])} · '
              '${duration ?? 'Duración por confirmar'}'
              '${duration == null ? '' : ' min'}',
              style: Theme.of(context).textTheme.bodyMedium,
            ),
            const SizedBox(height: 4),
            Text(
              'Sede: ${training['sede'] ?? 'Por confirmar'}',
              style: Theme.of(context).textTheme.bodySmall
                  ?.copyWith(color: UniColors.inkSoft),
            ),
            if (error != null) ...[
              const SizedBox(height: 10),
              Text(
                error,
                key: ValueKey('check-in-error-$trainingId'),
                style: Theme.of(context).textTheme.bodySmall
                    ?.copyWith(color: UniColors.redDark),
              ),
            ],
            if (isPendingSync) ...[
              const SizedBox(height: 8),
              Text(
                'Pendiente de sincronizar',
                key: ValueKey('check-in-pending-$trainingId'),
                style: Theme.of(context).textTheme.labelMedium?.copyWith(
                  color: UniColors.gold,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ],
            const SizedBox(height: 12),
            Align(
              alignment: Alignment.centerRight,
              child: FilledButton.icon(
                key: ValueKey('check-in-$trainingId'),
                onPressed:
                    trainingId == null ||
                        playerId == null ||
                        isInProgress ||
                        isRegistered
                    ? null
                    : () => _registerCheckIn(trainingId, playerId),
                icon: isInProgress
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : Icon(
                        isRegistered
                            ? Icons.verified_outlined
                            : Icons.how_to_reg_outlined,
                      ),
                label: Text(
                  isInProgress
                      ? 'Registrando...'
                      : isPendingSync
                      ? 'Pendiente de sincronizar'
                      : isRegistered
                      ? 'Asistencia registrada'
                      : 'Registrar asistencia',
                ),
                style: FilledButton.styleFrom(backgroundColor: accent),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _registerCheckIn(int trainingId, int playerId) async {
    if (_checkInsInProgress.contains(trainingId) ||
        _registeredCheckIns.contains(trainingId)) {
      return;
    }

    final auth = context.read<AuthController>();
    setState(() {
      _checkInsInProgress.add(trainingId);
      _checkInErrors.remove(trainingId);
    });

    try {
      final response = await auth.postAuthenticated(
        '/jugador/entrenamientos/$trainingId/checkin',
        const {},
      );
      if (_identifier(response['id_entrenamiento']) != trainingId ||
          _identifier(response['id_jugador']) != playerId) {
        throw const ApiRequestException(
          'La API no confirmó el entrenamiento y jugador seleccionados.',
        );
      }
      if (!mounted) return;
      setState(() {
        _checkInsInProgress.remove(trainingId);
        _registeredCheckIns.add(trainingId);
      });
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            response['offline_pending'] == true
                ? 'Asistencia guardada en este dispositivo; pendiente de sincronizar.'
                : 'Asistencia registrada correctamente.',
          ),
        ),
      );
    } on ApiRequestException catch (error) {
      _showCheckInError(trainingId, error.message);
    } on TimeoutException {
      _showCheckInError(
        trainingId,
        'La solicitud tardó demasiado. Comprueba tu conexión e inténtalo de nuevo.',
      );
    } on Exception {
      _showCheckInError(
        trainingId,
        'No se pudo conectar con la API. Comprueba tu conexión e inténtalo de nuevo.',
      );
    }
  }

  Future<void> _scanCheckInQr(
    List<Map<String, dynamic>> trainings,
    int playerId,
  ) async {
    final trainingId = await Navigator.of(context).push<int>(
      MaterialPageRoute<int>(
        builder: (_) =>
            CheckInQrScannerPage(cameraBuilder: widget.checkInQrCameraBuilder),
      ),
    );
    if (!mounted || trainingId == null) return;

    final belongsToPlayerTrainings = trainings.any(
      (training) => _identifier(training['id_entrenamiento']) == trainingId,
    );
    if (!belongsToPlayerTrainings) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'El QR no corresponde a un entrenamiento de tu selección.',
          ),
        ),
      );
      return;
    }

    await _registerCheckIn(trainingId, playerId);
  }

  void _showCheckInError(int trainingId, String message) {
    if (!mounted) return;
    setState(() {
      _checkInsInProgress.remove(trainingId);
      _checkInErrors[trainingId] = message;
    });
  }

  List<Map<String, dynamic>> _orderedInstitutionSelections(
    List<Map<String, dynamic>> selections,
  ) {
    final ordered = <Map<String, dynamic>>[];
    final male = selections.where((selection) => selection['rama'] == 'M');
    final female = selections.where((selection) => selection['rama'] == 'F');
    if (male.isNotEmpty) ordered.add(male.first);
    if (female.isNotEmpty) ordered.add(female.first);
    final firstIds = ordered
        .map((selection) => selection['id_seleccion'])
        .toSet();
    ordered.addAll(
      selections.where(
        (selection) => !firstIds.contains(selection['id_seleccion']),
      ),
    );
    return ordered;
  }

  Widget _institutionSelectionGrid(
    List<Map<String, dynamic>> selections,
    List<Map<String, dynamic>> players,
    Color accent,
  ) => LayoutBuilder(
    builder: (context, constraints) {
      final columns = constraints.maxWidth >= 560 ? 2 : 1;
      final cardWidth = (constraints.maxWidth - (columns - 1) * 12) / columns;
      return Wrap(
        spacing: 12,
        runSpacing: 12,
        children: _orderedInstitutionSelections(selections).map((selection) {
          final teamPlayers = players
              .where(
                (player) => player['id_seleccion'] == selection['id_seleccion'],
              )
              .length;
          return SizedBox(
            width: cardWidth,
            child: _DataCard(
              icon: Icons.groups_2_outlined,
              accent: accent,
              title: selection['nombre'] as String? ?? 'Selección',
              subtitle:
                  '${selection['rama'] == 'F' ? 'Femenil' : 'Varonil'} · '
                  'Entrenador: ${selection['entrenador'] ?? '—'} · '
                  '$teamPlayers jugadores',
              trailing: selection['activa'] == true ? 'Activa' : 'Inactiva',
            ),
          );
        }).toList(),
      );
    },
  );

  Widget _institutionMatchGroups(
    BuildContext context,
    List<Map<String, dynamic>> selections,
    List<Map<String, dynamic>> matches,
    Color accent,
  ) {
    if (selections.isEmpty) {
      return const _EmptyPanel(
        message: 'Crea una selección para comenzar su calendario.',
      );
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: _orderedInstitutionSelections(selections).map((selection) {
        final selectionMatches = matches
            .where(
              (match) =>
                  match['id_seleccion_calendario'] == selection['id_seleccion'],
            )
            .toList(growable: false);
        final upcoming = selectionMatches
            .where((match) => match['estado'] == 'programado')
            .toList(growable: false);
        final finished = selectionMatches
            .where((match) => match['estado'] == 'finalizado')
            .toList(growable: false);
        final branch = selection['rama'] == 'F' ? 'Femenil' : 'Varonil';
        return Padding(
          padding: const EdgeInsets.only(bottom: 18),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                '$branch · ${selection['nombre'] ?? 'Selección'}',
                style: Theme.of(context).textTheme.titleMedium,
              ),
              const SizedBox(height: 8),
              Text('Próximos partidos (${upcoming.length})'),
              const SizedBox(height: 6),
              _matchList(context, upcoming, accent),
              const SizedBox(height: 8),
              Text('Partidos finalizados (${finished.length})'),
              const SizedBox(height: 6),
              _matchList(context, finished, accent),
            ],
          ),
        );
      }).toList(),
    );
  }

  Widget _matchList(
    BuildContext context,
    List<Map<String, dynamic>> matches,
    Color accent,
  ) {
    if (matches.isEmpty) {
      return const _EmptyPanel(
        message: 'No hay partidos registrados en esta sección.',
      );
    }
    return Column(
      children: matches
          .take(8)
          .map((match) => _matchCard(context, match, accent))
          .toList(),
    );
  }

  Widget _matchCard(
    BuildContext context,
    Map<String, dynamic> match,
    Color accent,
  ) => _DataCard(
    icon: Icons.sports_basketball,
    accent: accent,
    title: '${match['seleccion_local']} vs ${match['seleccion_visita']}',
    subtitle:
        '${match['torneo']} · ${_formatDate(match['fecha_hora'])} · ${match['sede']}',
    trailing: match['estado'] == 'finalizado'
        ? '${match['marcador_local']} - ${match['marcador_visita']}'
        : 'Programado',
    onTap: match['id_partido'] == null
        ? null
        : () => context.push('/calendar/${match['id_partido']}'),
  );

  Widget _calendarButton(BuildContext context, Color accent) => Align(
    alignment: Alignment.centerRight,
    child: TextButton.icon(
      onPressed: () => context.push('/calendar'),
      icon: Icon(Icons.calendar_month_outlined, color: accent),
      label: const Text('Ver calendario completo'),
    ),
  );

  Widget _routineCard(Map<String, dynamic> routine, Color accent) => _DataCard(
    icon: Icons.fitness_center,
    accent: accent,
    title: routine['descripcion'] as String? ?? 'Rutina',
    subtitle:
        'Carga ${routine['carga']}/10 · Desde ${_formatDate(routine['fecha_inicio'])}'
        '${routine['fecha_fin'] == null ? '' : ' · Hasta ${_formatDate(routine['fecha_fin'])}'}',
    trailing: 'Activa',
  );

  Widget _injuryCard(
    Map<String, dynamic> injury,
    Color accent, {
    required bool showPrivate,
  }) => _DataCard(
    icon: Icons.healing_outlined,
    accent: accent,
    title: '${injury['tipo']} · ${injury['jugador'] ?? 'Mi lesión'}',
    subtitle:
        '${injury['dias_restantes']} días restantes'
        '${showPrivate && injury['observacion'] != null ? ' · ${injury['observacion']}' : ''}',
    trailing: 'Activa',
  );

  Widget _statisticsCard(List<Map<String, dynamic>> statistics, Color accent) {
    final labels = <String, String>{
      'puntos': 'Puntos',
      'rebotes': 'Rebotes',
      'asistencias': 'Asistencias',
      'robos': 'Robos',
      'bloqueos': 'Bloqueos',
      'minutos': 'Minutos',
      'faltas': 'Faltas',
    };
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Wrap(
          spacing: 18,
          runSpacing: 14,
          children: statistics.map((stat) {
            final metric = stat['metrica'] as String? ?? '';
            return SizedBox(
              width: 96,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    '${stat['total']}',
                    style: AppTheme.scoreboard.copyWith(
                      color: accent,
                      fontSize: 25,
                    ),
                  ),
                  Text(
                    labels[metric] ?? metric,
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ],
              ),
            );
          }).toList(),
        ),
      ),
    );
  }

  Widget _section(String title, IconData icon, Color accent) => Row(
    children: [
      Icon(icon, color: accent, size: 21),
      const SizedBox(width: 9),
      Expanded(
        child: Text(title, style: Theme.of(context).textTheme.titleLarge),
      ),
    ],
  );

  DateTime? _date(Object? value) {
    if (value is DateTime) return value;
    if (value is String) return DateTime.tryParse(value);
    return null;
  }

  String _formatDate(Object? value) {
    final date = _date(value);
    if (date == null) return 'Fecha por confirmar';
    final local = date.toLocal();
    final day = local.day.toString().padLeft(2, '0');
    final month = local.month.toString().padLeft(2, '0');
    final hour = local.hour.toString().padLeft(2, '0');
    final minute = local.minute.toString().padLeft(2, '0');
    return '$day/$month · $hour:$minute';
  }

  Map<String, dynamic>? _nextMatch(List<Map<String, dynamic>> matches) {
    final upcoming =
        matches.where((match) {
          final date = _date(match['fecha_hora']);
          return match['estado'] == 'programado' &&
              date != null &&
              date.isAfter(DateTime.now());
        }).toList()..sort(
          (a, b) => _date(a['fecha_hora'])!.compareTo(_date(b['fecha_hora'])!),
        );
    return upcoming.firstOrNull;
  }

  List<Map<String, dynamic>> _maps(Object? value) =>
      (value as List? ?? const []).whereType<Map<String, dynamic>>().toList();

  int? _identifier(Object? value) {
    if (value is int) return value;
    if (value is num) return value.toInt();
    return int.tryParse(value?.toString() ?? '');
  }

  String _labelPosition(Object? value) => switch (value) {
    'ala_pivot' => 'Ala-pívot',
    'pivot' => 'Pívot',
    'base' => 'Base',
    'escolta' => 'Escolta',
    'alero' => 'Alero',
    _ => 'Posición por asignar',
  };
}

class _AnalyticsChartCard extends StatelessWidget {
  const _AnalyticsChartCard({required this.chart});

  final Map<String, dynamic> chart;

  @override
  Widget build(BuildContext context) {
    final encodedImage = chart['imagen_base64'] as String? ?? '';
    final title = chart['titulo'] as String? ?? 'Gráfica';
    final analysis = chart['analisis'] as String? ?? '';
    Uint8List? imageBytes;
    if (encodedImage.isNotEmpty) {
      try {
        imageBytes = base64Decode(encodedImage);
      } on FormatException {
        imageBytes = null;
      }
    }

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(title, style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 6),
            Text(analysis, style: Theme.of(context).textTheme.bodySmall),
            const SizedBox(height: 12),
            if (imageBytes == null)
              const _EmptyPanel(
                message: 'La gráfica no tiene un formato válido.',
              )
            else
              Semantics(
                image: true,
                label: title,
                child: AspectRatio(
                  aspectRatio: 1.82,
                  child: Image.memory(imageBytes, fit: BoxFit.contain),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class _MetricCard extends StatelessWidget {
  const _MetricCard({
    required this.icon,
    required this.label,
    required this.value,
    required this.accent,
  });

  final IconData icon;
  final String label;
  final String value;
  final Color accent;

  @override
  Widget build(BuildContext context) => DashboardStatCard(
    icon: icon,
    label: label,
    value: value,
    detail: 'Datos actuales de la base',
    color: accent,
    tag: UniTag('ACTUAL', color: accent, icon: Icons.sync),
  );
}

class _DataCard extends StatelessWidget {
  const _DataCard({
    required this.icon,
    required this.accent,
    required this.title,
    required this.subtitle,
    required this.trailing,
    this.onTap,
  });

  final IconData icon;
  final Color accent;
  final String title;
  final String subtitle;
  final String trailing;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) => Card(
    margin: const EdgeInsets.only(bottom: 8),
    child: ListTile(
      leading: CircleAvatar(
        backgroundColor: accent.withValues(alpha: 0.1),
        child: Icon(icon, color: accent, size: 20),
      ),
      title: Text(title, maxLines: 1, overflow: TextOverflow.ellipsis),
      subtitle: Text(subtitle),
      trailing: trailing.isEmpty
          ? null
          : ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 105),
              child: Text(
                trailing,
                textAlign: TextAlign.end,
                style: Theme.of(context).textTheme.labelSmall
                    ?.copyWith(color: accent),
              ),
            ),
      onTap: onTap,
      isThreeLine: subtitle.length > 58,
    ),
  );
}

class _EmptyPanel extends StatelessWidget {
  const _EmptyPanel({required this.message});

  final String message;

  @override
  Widget build(BuildContext context) => Card(
    child: Padding(
      padding: const EdgeInsets.all(18),
      child: Row(
        children: [
          const Icon(Icons.info_outline, color: UniColors.inkSoft),
          const SizedBox(width: 12),
          Expanded(
            child: Text(message, style: Theme.of(context).textTheme.bodyMedium),
          ),
        ],
      ),
    ),
  );
}

class _ErrorPanel extends StatelessWidget {
  const _ErrorPanel({required this.message, required this.onRetry});

  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) => Card(
    child: Padding(
      padding: const EdgeInsets.all(18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(message, style: Theme.of(context).textTheme.bodyMedium),
          const SizedBox(height: 12),
          OutlinedButton.icon(
            onPressed: onRetry,
            icon: const Icon(Icons.refresh),
            label: const Text('Volver a intentar'),
          ),
        ],
      ),
    ),
  );
}
