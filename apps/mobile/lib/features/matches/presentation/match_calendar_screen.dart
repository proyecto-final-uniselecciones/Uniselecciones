import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../../app/auth_controller.dart';
import '../../../app/offline_notice.dart';
import '../../../app/theme.dart';

class MatchCalendarScreen extends StatefulWidget {
  const MatchCalendarScreen({super.key});

  @override
  State<MatchCalendarScreen> createState() => _MatchCalendarScreenState();
}

class _MatchCalendarScreenState extends State<MatchCalendarScreen> {
  late Future<Map<String, dynamic>> _workspace;
  int? _selectedSelectionId;

  @override
  void initState() {
    super.initState();
    _workspace = _loadWorkspace();
  }

  Future<Map<String, dynamic>> _loadWorkspace() =>
      context.read<AuthController>().getAuthenticated('/workspace');

  void _reload() {
    setState(() {
      _workspace = _loadWorkspace();
    });
  }

  @override
  Widget build(BuildContext context) {
    final width = MediaQuery.sizeOf(context).width;
    final horizontalPadding = width < 600 ? 16.0 : 28.0;
    return Scaffold(
      backgroundColor: UniColors.canvas,
      appBar: AppBar(
        title: const Text('Calendario de partidos'),
        actions: [
          IconButton(
            tooltip: 'Actualizar calendario',
            onPressed: _reload,
            icon: const Icon(Icons.refresh),
          ),
          const SizedBox(width: 8),
        ],
      ),
      body: FutureBuilder<Map<String, dynamic>>(
        future: _workspace,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snapshot.hasError) {
            return _RequestError(
              message: _errorMessage(snapshot.error),
              onRetry: _reload,
            );
          }

          final allMatches = _maps(snapshot.data?['partidos']);
          final selections = _maps(snapshot.data?['selecciones']);
          final availableSelectionIds = selections
              .map((selection) => selection['id_seleccion'])
              .toSet();
          final selectedSelectionId =
              availableSelectionIds.contains(_selectedSelectionId)
              ? _selectedSelectionId
              : null;
          final showSelectionFilter = selections.length > 1;
          final matches = selectedSelectionId == null
              ? allMatches
              : allMatches
                    .where((match) {
                      return match['id_seleccion_calendario'] ==
                              selectedSelectionId ||
                          match['id_sel_local'] == selectedSelectionId ||
                          match['id_sel_visita'] == selectedSelectionId;
                    })
                    .toList(growable: false);

          final pending =
              matches.where((match) => match['estado'] == 'programado').toList()
                ..sort(_compareByDate);
          final completed =
              matches.where((match) => match['estado'] == 'finalizado').toList()
                ..sort((a, b) => _compareByDate(b, a));
          final cancelled =
              matches.where((match) => match['estado'] == 'cancelado').toList()
                ..sort((a, b) => _compareByDate(b, a));

          return Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 960),
              child: ListView(
                padding: EdgeInsets.fromLTRB(
                  horizontalPadding,
                  24,
                  horizontalPadding,
                  40,
                ),
                children: [
                  if (snapshot.data?['_offline_cached'] == true)
                    const OfflineNotice(),
                  Text(
                    'Consulta fechas, sedes y resultados de tus partidos.',
                    style: Theme.of(context).textTheme.bodyLarge
                        ?.copyWith(color: UniColors.inkSoft),
                  ),
                  if (showSelectionFilter) ...[
                    const SizedBox(height: 18),
                    DropdownButtonFormField<int>(
                      initialValue: selectedSelectionId ?? 0,
                      isExpanded: true,
                      decoration: const InputDecoration(
                        labelText: 'Calendario de selección',
                        prefixIcon: Icon(Icons.sports_basketball),
                      ),
                      items: [
                        const DropdownMenuItem<int>(
                          value: 0,
                          child: Text('Todas las selecciones'),
                        ),
                        ...selections.map(
                          (selection) => DropdownMenuItem<int>(
                            value: selection['id_seleccion'] as int,
                            child: Text(
                              '${selection['nombre']} · '
                              '${selection['rama'] == 'F' ? 'Femenil' : 'Varonil'}',
                            ),
                          ),
                        ),
                      ],
                      onChanged: (value) => setState(
                        () => _selectedSelectionId = value == null || value == 0
                            ? null
                            : value,
                      ),
                    ),
                  ],
                  if (matches.isEmpty) ...[
                    const SizedBox(height: 20),
                    const _CalendarEmptyState(
                      message:
                          'No hay partidos registrados para esta selección.',
                    ),
                  ],
                  if (pending.isNotEmpty) ...[
                    const SizedBox(height: 26),
                    _SectionHeading(
                      title: 'Partidos pendientes',
                      icon: Icons.event_available,
                    ),
                    const SizedBox(height: 10),
                    ...pending.map((match) => _MatchTile(match: match)),
                  ],
                  if (completed.isNotEmpty) ...[
                    const SizedBox(height: 26),
                    _SectionHeading(
                      title: 'Partidos terminados',
                      icon: Icons.history,
                    ),
                    const SizedBox(height: 10),
                    ...completed.map((match) => _MatchTile(match: match)),
                  ],
                  if (cancelled.isNotEmpty) ...[
                    const SizedBox(height: 26),
                    _SectionHeading(
                      title: 'Partidos cancelados',
                      icon: Icons.event_busy,
                    ),
                    const SizedBox(height: 10),
                    ...cancelled.map((match) => _MatchTile(match: match)),
                  ],
                ],
              ),
            ),
          );
        },
      ),
    );
  }
}

class MatchDetailScreen extends StatefulWidget {
  const MatchDetailScreen({required this.matchId, super.key});

  final int matchId;

  @override
  State<MatchDetailScreen> createState() => _MatchDetailScreenState();
}

class _MatchDetailScreenState extends State<MatchDetailScreen> {
  late Future<Map<String, dynamic>> _match;

  @override
  void initState() {
    super.initState();
    _match = _loadMatch();
  }

  Future<Map<String, dynamic>> _loadMatch() => context
      .read<AuthController>()
      .getAuthenticated('/workspace/partidos/${widget.matchId}');

  void _reload() {
    setState(() => _match = _loadMatch());
  }

  @override
  Widget build(BuildContext context) {
    final width = MediaQuery.sizeOf(context).width;
    final horizontalPadding = width < 600 ? 16.0 : 28.0;
    return Scaffold(
      backgroundColor: UniColors.canvas,
      appBar: AppBar(title: const Text('Detalle del partido')),
      body: FutureBuilder<Map<String, dynamic>>(
        future: _match,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snapshot.hasError) {
            return _RequestError(
              message: _errorMessage(snapshot.error),
              onRetry: _reload,
            );
          }

          final match = snapshot.data ?? const <String, dynamic>{};
          final statistics = _maps(match['estadisticas']);
          return Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 960),
              child: ListView(
                padding: EdgeInsets.fromLTRB(
                  horizontalPadding,
                  24,
                  horizontalPadding,
                  40,
                ),
                children: [
                  if (match['_offline_cached'] == true) const OfflineNotice(),
                  _ScoreCard(match: match),
                  const SizedBox(height: 26),
                  const _SectionHeading(
                    title: 'Estadísticas del partido',
                    icon: Icons.query_stats,
                  ),
                  const SizedBox(height: 10),
                  if (statistics.isEmpty)
                    const _CalendarEmptyState(
                      message: 'Aún no se han registrado estadísticas para este partido.',
                    )
                  else
                    ..._statisticsByPlayer(
                      statistics,
                    ).map((stats) => _PlayerStatisticsCard(statistics: stats)),
                ],
              ),
            ),
          );
        },
      ),
    );
  }
}

class _MatchTile extends StatelessWidget {
  const _MatchTile({required this.match});

  final Map<String, dynamic> match;

  @override
  Widget build(BuildContext context) {
    final matchId = int.tryParse('${match['id_partido']}');
    final local = match['seleccion_local'] as String? ?? 'Local';
    final visitor = match['seleccion_visita'] as String? ?? 'Visitante';
    final state = match['estado'] as String? ?? 'programado';
    final score = _score(match);
    final subtitle = [
      '${_formatDate(match['fecha_hora'])} · '
          '${match['sede'] ?? 'Sede por confirmar'}',
      match['torneo'] ?? 'Torneo',
      if (score != null) _stateLabel(state),
    ].join('\n');

    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: ListTile(
        leading: const CircleAvatar(
          backgroundColor: UniColors.canvas,
          child: Icon(Icons.sports_basketball, color: UniColors.red),
        ),
        title: Text(
          '$local vs $visitor',
          maxLines: 2,
          overflow: TextOverflow.ellipsis,
        ),
        subtitle: Text(subtitle, maxLines: 3, overflow: TextOverflow.ellipsis),
        isThreeLine: true,
        trailing: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 90),
          child: Text(
            score ?? _stateLabel(state),
            maxLines: 2,
            textAlign: TextAlign.end,
            overflow: TextOverflow.ellipsis,
            style: score == null
                ? Theme.of(context).textTheme.labelSmall?.copyWith(
                    color: UniColors.ink,
                    fontWeight: FontWeight.w700,
                  )
                : AppTheme.scoreboard.copyWith(
                    color: UniColors.red,
                    fontSize: 22,
                  ),
          ),
        ),
        onTap: matchId == null
            ? null
            : () => context.push('/calendar/$matchId'),
      ),
    );
  }
}

class _ScoreCard extends StatelessWidget {
  const _ScoreCard({required this.match});

  final Map<String, dynamic> match;

  @override
  Widget build(BuildContext context) {
    final localScore = match['marcador_local'];
    final visitorScore = match['marcador_visita'];
    final hasScore = localScore != null && visitorScore != null;
    final local = match['seleccion_local'] as String? ?? 'Local';
    final visitor = match['seleccion_visita'] as String? ?? 'Visitante';

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(22),
        child: Column(
          children: [
            Text(
              '${match['torneo'] ?? 'Partido'}'
              '${match['temporada'] == null ? '' : ' · ${match['temporada']}'}',
              textAlign: TextAlign.center,
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: 22),
            Row(
              children: [
                Expanded(child: _TeamName(name: local)),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 14),
                  child: Text(
                    hasScore ? '$localScore - $visitorScore' : 'VS',
                    style: AppTheme.scoreboard.copyWith(
                      color: UniColors.red,
                      fontSize: 32,
                    ),
                  ),
                ),
                Expanded(child: _TeamName(name: visitor, alignEnd: true)),
              ],
            ),
            const SizedBox(height: 14),
            Chip(
              label: Text(_stateLabel(match['estado'] as String? ?? '')),
              labelStyle: Theme.of(context).textTheme.labelMedium
                  ?.copyWith(color: UniColors.ink, fontWeight: FontWeight.w700),
              backgroundColor: UniColors.canvas,
              side: const BorderSide(color: UniColors.line),
              visualDensity: VisualDensity.compact,
            ),
            const Divider(height: 26),
            _MatchDetailLine(
              icon: Icons.schedule,
              text: _formatDate(match['fecha_hora']),
            ),
            const SizedBox(height: 10),
            _MatchDetailLine(
              icon: Icons.place_outlined,
              text: match['sede'] as String? ?? 'Sede por confirmar',
            ),
          ],
        ),
      ),
    );
  }
}

class _TeamName extends StatelessWidget {
  const _TeamName({required this.name, this.alignEnd = false});

  final String name;
  final bool alignEnd;

  @override
  Widget build(BuildContext context) => Text(
    name,
    textAlign: alignEnd ? TextAlign.end : TextAlign.start,
    maxLines: 3,
    overflow: TextOverflow.ellipsis,
    style: Theme.of(context).textTheme.titleMedium
        ?.copyWith(fontWeight: FontWeight.w700),
  );
}

class _MatchDetailLine extends StatelessWidget {
  const _MatchDetailLine({required this.icon, required this.text});

  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) => Row(
    children: [
      Icon(icon, size: 18, color: UniColors.inkSoft),
      const SizedBox(width: 10),
      Expanded(child: Text(text)),
    ],
  );
}

class _PlayerStatisticsCard extends StatelessWidget {
  const _PlayerStatisticsCard({required this.statistics});

  final List<Map<String, dynamic>> statistics;

  @override
  Widget build(BuildContext context) {
    final playerName = statistics.first['jugador'] as String? ?? 'Jugador';
    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(playerName, style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: statistics.map((stat) {
                final metric = stat['metrica'] as String? ?? '';
                return Chip(
                  avatar: const Icon(
                    Icons.query_stats,
                    size: 17,
                    color: UniColors.inkSoft,
                  ),
                  label: Text(
                    '${_metricLabel(metric)}: ${_formatNumber(stat['valor'])}',
                    style: Theme.of(context).textTheme.labelSmall?.copyWith(
                      color: UniColors.ink,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                  backgroundColor: UniColors.canvas,
                  side: const BorderSide(color: UniColors.line),
                  visualDensity: VisualDensity.compact,
                );
              }).toList(),
            ),
          ],
        ),
      ),
    );
  }
}

class _SectionHeading extends StatelessWidget {
  const _SectionHeading({required this.title, required this.icon});

  final String title;
  final IconData icon;

  @override
  Widget build(BuildContext context) => Row(
    children: [
      Icon(icon, color: UniColors.red),
      const SizedBox(width: 9),
      Expanded(
        child: Text(
          title,
          maxLines: 2,
          overflow: TextOverflow.ellipsis,
          style: Theme.of(context).textTheme.titleLarge,
        ),
      ),
    ],
  );
}

class _CalendarEmptyState extends StatelessWidget {
  const _CalendarEmptyState({required this.message});

  final String message;

  @override
  Widget build(BuildContext context) => Center(
    child: ConstrainedBox(
      constraints: const BoxConstraints(maxWidth: 520),
      child: Card(
        margin: const EdgeInsets.all(24),
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Row(
            children: [
              const Icon(Icons.event_busy, color: UniColors.inkSoft),
              const SizedBox(width: 14),
              Expanded(child: Text(message)),
            ],
          ),
        ),
      ),
    ),
  );
}

class _RequestError extends StatelessWidget {
  const _RequestError({required this.message, required this.onRetry});

  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) => Center(
    child: ConstrainedBox(
      constraints: const BoxConstraints(maxWidth: 520),
      child: Card(
        margin: const EdgeInsets.all(24),
        child: Padding(
          padding: const EdgeInsets.all(22),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Icon(
                Icons.wifi_off_rounded,
                size: 30,
                color: UniColors.red,
              ),
              const SizedBox(height: 12),
              Text(message, textAlign: TextAlign.center),
              const SizedBox(height: 16),
              OutlinedButton.icon(
                onPressed: onRetry,
                icon: const Icon(Icons.refresh),
                label: const Text('Volver a intentar'),
              ),
            ],
          ),
        ),
      ),
    ),
  );
}

List<Map<String, dynamic>> _maps(Object? value) =>
    (value as List? ?? const []).whereType<Map<String, dynamic>>().toList();

List<List<Map<String, dynamic>>> _statisticsByPlayer(
  List<Map<String, dynamic>> statistics,
) {
  final grouped = <String, List<Map<String, dynamic>>>{};
  for (final stat in statistics) {
    final playerId = '${stat['id_jugador']}';
    grouped.putIfAbsent(playerId, () => []).add(stat);
  }
  return grouped.values.toList();
}

int _compareByDate(Map<String, dynamic> a, Map<String, dynamic> b) {
  final left = _date(a['fecha_hora']) ?? DateTime(9999);
  final right = _date(b['fecha_hora']) ?? DateTime(9999);
  return left.compareTo(right);
}

DateTime? _date(Object? value) {
  if (value is DateTime) return value;
  if (value is String) return DateTime.tryParse(value);
  return null;
}

String _formatDate(Object? value) {
  final date = _date(value);
  if (date == null) return 'Fecha por confirmar';
  final local = date.toLocal();
  const weekdays = [
    'Lunes',
    'Martes',
    'Miércoles',
    'Jueves',
    'Viernes',
    'Sábado',
    'Domingo',
  ];
  final day = local.day.toString().padLeft(2, '0');
  final month = local.month.toString().padLeft(2, '0');
  final hour = local.hour.toString().padLeft(2, '0');
  final minute = local.minute.toString().padLeft(2, '0');
  return '${weekdays[local.weekday - 1]} $day/$month · $hour:$minute';
}

String? _score(Map<String, dynamic> match) {
  final home = match['marcador_local'];
  final visitor = match['marcador_visita'];
  if (home == null || visitor == null) return null;
  return '$home - $visitor';
}

String _stateLabel(String state) => switch (state) {
  'finalizado' => 'Finalizado',
  'cancelado' => 'Cancelado',
  _ => 'Programado',
};

String _metricLabel(String metric) => switch (metric) {
  'minutos' => 'Minutos',
  'puntos' => 'Puntos',
  'rebotes' => 'Rebotes',
  'asistencias' => 'Asistencias',
  'robos' => 'Robos',
  'bloqueos' => 'Bloqueos',
  'faltas' => 'Faltas',
  _ => metric,
};

String _formatNumber(Object? value) {
  if (value is num && value == value.roundToDouble()) {
    return value.toInt().toString();
  }
  return '$value';
}

String _errorMessage(Object? error) => error is ApiRequestException
    ? error.message
    : 'No se pudo conectar con la API. Comprueba tu conexión e inténtalo de nuevo.';
