import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../../app/auth_controller.dart';
import '../../../app/theme.dart';
import 'checkin_qr.dart';

class CoachManagementScreen extends StatefulWidget {
  const CoachManagementScreen({super.key});

  @override
  State<CoachManagementScreen> createState() => _CoachManagementScreenState();
}

class _CoachManagementScreenState extends State<CoachManagementScreen> {
  Map<String, dynamic> _catalogs = const {};
  Map<String, dynamic> _workspace = const {};
  bool _loading = true;
  String? _error;

  List<Map<String, dynamic>> _list(Object? value) =>
      (value as List? ?? const []).whereType<Map<String, dynamic>>().toList();

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _refresh());
  }

  Future<void> _refresh() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final auth = context.read<AuthController>();
      final values = await Future.wait([
        auth.getAuthenticated('/entrenador/catalogos'),
        auth.getAuthenticated('/workspace'),
      ]);
      if (!mounted) return;
      setState(() {
        _catalogs = values[0];
        _workspace = values[1];
      });
    } on ApiRequestException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } on Exception {
      if (mounted) setState(() => _error = 'No se pudieron cargar los datos.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _create(String kind) async {
    final payload = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (_) => _CoachActionDialog(
        kind: kind,
        selections: _list(_catalogs['selecciones']),
        players: _list(_catalogs['jugadores']),
        venues: _list(_catalogs['sedes']),
        matches: _list(_catalogs['partidos']),
      ),
    );
    if (payload == null || !mounted) return;
    final auth = context.read<AuthController>();
    try {
      if (kind == 'training') {
        await auth.postAuthenticated('/entrenador/entrenamientos', payload);
      } else if (kind == 'routine') {
        await auth.postAuthenticated('/entrenador/rutinas', payload);
      } else if (kind == 'injury') {
        await auth.postAuthenticated('/entrenador/lesiones', payload);
      } else if (kind == 'result') {
        final matchId = payload.remove('id_partido');
        await auth.putAuthenticated(
          '/entrenador/partidos/$matchId/resultado',
          payload,
        );
      } else {
        final matchId = payload.remove('id_partido');
        await auth.putAuthenticated(
          '/entrenador/partidos/$matchId/estadisticas',
          payload,
        );
      }
      _message('Cambios guardados.');
      await _refresh();
    } on ApiRequestException catch (error) {
      _message(error.message);
    } on Exception {
      _message('No se pudo guardar la información.');
    }
  }

  Future<void> _recover(Map<String, dynamic> injury) async {
    try {
      await context.read<AuthController>().patchAuthenticated(
        '/entrenador/lesiones/${injury['id_lesion']}/recuperacion',
        const {},
      );
      _message('Se registró la recuperación.');
      await _refresh();
    } on ApiRequestException catch (error) {
      _message(error.message);
    } on Exception {
      _message('No se pudo actualizar la lesión.');
    }
  }

  void _message(String message) {
    if (!mounted) return;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }

  @override
  Widget build(BuildContext context) {
    final trainings = _list(_workspace['entrenamientos']);
    final routines = _list(_workspace['rutinas']);
    final injuries = _list(_workspace['lesiones']);
    final matches = _list(_catalogs['partidos']);
    final players = _list(_catalogs['jugadores']);
    final hasPendingMatch = matches.any(
      (match) => match['estado'] == 'programado',
    );
    final hasCompletedMatch = matches.any(
      (match) => match['estado'] == 'finalizado',
    );
    final width = MediaQuery.sizeOf(context).width;
    return Scaffold(
      appBar: AppBar(
        leading: IconButton(
          tooltip: 'Volver al panel',
          onPressed: () {
            if (context.canPop()) {
              context.pop();
            } else {
              context.go('/home');
            }
          },
          icon: const Icon(Icons.arrow_back),
        ),
        title: const Text('Administración deportiva'),
        actions: [
          IconButton(
            tooltip: 'Actualizar',
            onPressed: _loading ? null : _refresh,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 1000),
          child: ListView(
            padding: EdgeInsets.fromLTRB(
              width < 600 ? 16 : 28,
              24,
              width < 600 ? 16 : 28,
              36,
            ),
            children: [
              Text(
                'Tu selección en marcha',
                style: Theme.of(context).textTheme.headlineMedium,
              ),
              const SizedBox(height: 6),
              Text(
                'Programa sesiones, asigna rutinas, registra lesiones y cierra partidos de tu equipo.',
                style: Theme.of(context).textTheme.bodyMedium
                    ?.copyWith(color: UniColors.inkSoft),
              ),
              const SizedBox(height: 18),
              Wrap(
                spacing: 10,
                runSpacing: 10,
                children: [
                  FilledButton.icon(
                    onPressed: _loading ? null : () => _create('training'),
                    icon: const Icon(Icons.event_available),
                    label: const Text('Programar entrenamiento'),
                  ),
                  OutlinedButton.icon(
                    onPressed: _loading || players.isEmpty
                        ? null
                        : () => _create('routine'),
                    icon: const Icon(Icons.fitness_center),
                    label: const Text('Asignar rutina'),
                  ),
                  OutlinedButton.icon(
                    onPressed: _loading || players.isEmpty
                        ? null
                        : () => _create('injury'),
                    icon: const Icon(Icons.healing_outlined),
                    label: const Text('Registrar lesión'),
                  ),
                  OutlinedButton.icon(
                    onPressed: _loading || !hasPendingMatch || players.isEmpty
                        ? null
                        : () => _create('result'),
                    icon: const Icon(Icons.scoreboard_outlined),
                    label: const Text('Finalizar partido'),
                  ),
                  OutlinedButton.icon(
                    onPressed: _loading || !hasCompletedMatch || players.isEmpty
                        ? null
                        : () => _create('stats'),
                    icon: const Icon(Icons.query_stats),
                    label: const Text('Registrar estadísticas'),
                  ),
                ],
              ),
              if (_loading) ...[
                const SizedBox(height: 18),
                const LinearProgressIndicator(),
              ],
              if (_error != null) ...[
                const SizedBox(height: 18),
                Card(
                  child: ListTile(
                    leading: const Icon(
                      Icons.error_outline,
                      color: UniColors.redDark,
                    ),
                    title: Text(_error!),
                    trailing: IconButton(
                      onPressed: _refresh,
                      icon: const Icon(Icons.refresh),
                    ),
                  ),
                ),
              ],
              const SizedBox(height: 26),
              _section('Entrenamientos próximos', Icons.event_available),
              const SizedBox(height: 10),
              if (!_loading && trainings.isEmpty)
                const _EmptyCoachCard(
                  message: 'Aún no has programado sesiones.',
                )
              else
                ...trainings.map((item) {
                  final trainingId = _identifier(item['id_entrenamiento']);
                  final title = item['tipo'] as String? ?? 'Entrenamiento';
                  final details =
                      '${_date(item['fecha_hora'])} · '
                      '${item['duracion_min']} min · '
                      '${item['sede'] ?? 'Sede pendiente'}';
                  return Card(
                    margin: const EdgeInsets.only(bottom: 8),
                    child: ListTile(
                      leading: const Icon(
                        Icons.fitness_center,
                        color: UniRoleAccent.entrenador,
                      ),
                      title: Text(title),
                      subtitle: Text(details),
                      trailing: IconButton(
                        key: ValueKey('show-check-in-qr-$trainingId'),
                        tooltip: 'Mostrar QR de asistencia',
                        onPressed: trainingId == null
                            ? null
                            : () => _showTrainingQr(trainingId, title, details),
                        icon: const Icon(Icons.qr_code_2),
                      ),
                    ),
                  );
                }),
              const SizedBox(height: 26),
              _section('Lesiones activas', Icons.health_and_safety_outlined),
              const SizedBox(height: 10),
              if (!_loading && injuries.isEmpty)
                const _EmptyCoachCard(
                  message: 'No hay lesiones activas registradas.',
                )
              else
                ...injuries.map(
                  (item) => Card(
                    margin: const EdgeInsets.only(bottom: 8),
                    child: ListTile(
                      leading: const Icon(
                        Icons.healing_outlined,
                        color: UniColors.red,
                      ),
                      title: Text('${item['jugador']}: ${item['tipo']}'),
                      subtitle: Text(
                        '${item['dias_restantes']} días restantes${item['observacion'] == null ? '' : ' · ${item['observacion']}'}',
                      ),
                      trailing: TextButton(
                        onPressed: () => _recover(item),
                        child: const Text('Dar de alta'),
                      ),
                    ),
                  ),
                ),
              const SizedBox(height: 26),
              _section('Rutinas vigentes', Icons.fitness_center),
              const SizedBox(height: 10),
              if (!_loading && routines.isEmpty)
                const _EmptyCoachCard(message: 'Aún no hay rutinas asignadas.')
              else
                ...routines.map(
                  (item) => _rowCard(
                    Icons.assignment_outlined,
                    '${item['jugador']}: ${item['descripcion']}',
                    'Carga ${item['carga']}/10 · Desde ${_date(item['fecha_inicio'])}',
                  ),
                ),
              const SizedBox(height: 26),
              _section('Resultados', Icons.emoji_events_outlined),
              const SizedBox(height: 10),
              if (!_loading && matches.isEmpty)
                const _EmptyCoachCard(
                  message: 'La institución aún no ha programado partidos.',
                )
              else
                ...matches.map(
                  (item) => _rowCard(
                    Icons.sports_basketball,
                    '${item['seleccion_local']} vs ${item['seleccion_visita']}',
                    '${item['torneo']} · ${_date(item['fecha_hora'])} · ${item['estado']}',
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _section(String title, IconData icon) => Row(
    children: [
      Icon(icon, color: UniRoleAccent.entrenador),
      const SizedBox(width: 9),
      Text(title, style: Theme.of(context).textTheme.titleLarge),
    ],
  );

  Widget _rowCard(IconData icon, String title, String subtitle) => Card(
    margin: const EdgeInsets.only(bottom: 8),
    child: ListTile(
      leading: Icon(icon, color: UniRoleAccent.entrenador),
      title: Text(title),
      subtitle: Text(subtitle),
    ),
  );

  Future<void> _showTrainingQr(int trainingId, String title, String details) =>
      showDialog<void>(
        context: context,
        builder: (_) => TrainingCheckInQrDialog(
          trainingId: trainingId,
          trainingTitle: title,
          trainingDetails: details,
        ),
      );

  int? _identifier(Object? value) {
    if (value is int) return value;
    if (value is num) return value.toInt();
    return int.tryParse(value?.toString() ?? '');
  }

  String _date(Object? value) {
    final date = value is String ? DateTime.tryParse(value) : null;
    if (date == null) return 'Fecha por confirmar';
    final local = date.toLocal();
    return '${local.day.toString().padLeft(2, '0')}/${local.month.toString().padLeft(2, '0')} · '
        '${local.hour.toString().padLeft(2, '0')}:${local.minute.toString().padLeft(2, '0')}';
  }
}

class _CoachActionDialog extends StatefulWidget {
  const _CoachActionDialog({
    required this.kind,
    required this.selections,
    required this.players,
    required this.venues,
    required this.matches,
  });

  final String kind;
  final List<Map<String, dynamic>> selections;
  final List<Map<String, dynamic>> players;
  final List<Map<String, dynamic>> venues;
  final List<Map<String, dynamic>> matches;

  @override
  State<_CoachActionDialog> createState() => _CoachActionDialogState();
}

class _CoachActionDialogState extends State<_CoachActionDialog> {
  final _form = GlobalKey<FormState>();
  final _type = TextEditingController();
  // Nombre de la instalación cuando la institución aún no registró sedes.
  final _venueName = TextEditingController();
  final _description = TextEditingController();
  final _durationOrDays = TextEditingController(text: '60');
  final _load = TextEditingController(text: '5');
  final _observation = TextEditingController();
  final _homeScore = TextEditingController();
  final _awayScore = TextEditingController();
  int? _selectionId;
  int? _venueId;
  int? _playerId;
  int? _matchId;
  DateTime _date = DateTime.now().add(const Duration(days: 1));
  TimeOfDay _time = const TimeOfDay(hour: 18, minute: 0);
  DateTime? _endDate;
  final Map<int, Map<String, TextEditingController>> _statistics = {};
  static const _metrics = <String, String>{
    'puntos': 'PTS',
    'rebotes': 'REB',
    'asistencias': 'AST',
    'robos': 'ROB',
    'bloqueos': 'BLK',
    'minutos': 'MIN',
    'faltas': 'FAL',
  };

  @override
  void initState() {
    super.initState();
    if (widget.selections.isNotEmpty) {
      _selectionId = widget.selections.first['id_seleccion'] as int;
    }
    if (widget.venues.isNotEmpty) {
      _venueId = widget.venues.first['id_sede'] as int;
    }
    if (widget.players.isNotEmpty) {
      _playerId = widget.players.first['id_jugador'] as int;
    }
    final matches = widget.kind == 'stats'
        ? widget.matches.where((match) => match['estado'] == 'finalizado')
        : widget.matches.where((match) => match['estado'] == 'programado');
    if (matches.isNotEmpty) _matchId = matches.first['id_partido'] as int;
    if (widget.kind == 'result' || widget.kind == 'stats') {
      for (final player in widget.players) {
        final id = player['id_jugador'] as int;
        _statistics[id] = {
          for (final metric in _metrics.keys)
            metric: TextEditingController(
              text: widget.kind == 'result' ? '0' : '',
            ),
        };
      }
    }
  }

  @override
  void dispose() {
    _type.dispose();
    _venueName.dispose();
    _description.dispose();
    _durationOrDays.dispose();
    _load.dispose();
    _observation.dispose();
    _homeScore.dispose();
    _awayScore.dispose();
    for (final values in _statistics.values) {
      for (final controller in values.values) {
        controller.dispose();
      }
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final title = switch (widget.kind) {
      'training' => 'Programar entrenamiento',
      'routine' => 'Asignar rutina',
      'injury' => 'Registrar lesión',
      'result' => 'Finalizar partido',
      _ => 'Registrar estadísticas del partido',
    };
    return AlertDialog(
      title: Text(title),
      content: SizedBox(
        width: 560,
        child: Form(
          key: _form,
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (widget.kind == 'training') _trainingFields(),
                if (widget.kind == 'routine') _routineFields(),
                if (widget.kind == 'injury') _injuryFields(),
                if (widget.kind == 'result') _resultFields(),
                if (widget.kind == 'stats') _statisticsOnlyFields(),
              ],
            ),
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('Cancelar'),
        ),
        FilledButton(
          // El estilo global usa ancho infinito para extender botones de
          // página completa. En las acciones de AlertDialog ese ancho rompe
          // el cálculo intrínseco y deja solo la barrera oscura en Windows.
          style: FilledButton.styleFrom(minimumSize: const Size(150, 54)),
          onPressed: _submit,
          child: Text(
            widget.kind == 'result'
                ? 'Guardar resultado'
                : widget.kind == 'stats'
                ? 'Guardar estadísticas'
                : 'Guardar',
          ),
        ),
      ],
    );
  }

  Widget _trainingFields() => Column(
    children: [
      _selectionPicker(),
      const SizedBox(height: 12),
      // Si la institución todavía no tiene sedes registradas, el entrenador
      // escribe el nombre de la instalación y la API la da de alta. Antes
      // aquí solo había una lista desplegable: con la lista vacía no había
      // nada que elegir y el formulario nunca se podía guardar.
      if (widget.venues.isEmpty)
        _field(_venueName, 'Instalación (escribe el nombre)')
      else
        DropdownButtonFormField<int>(
          initialValue: _venueId,
          decoration: const InputDecoration(labelText: 'Instalación'),
          items: widget.venues
              .map(
                (venue) => DropdownMenuItem(
                  value: venue['id_sede'] as int,
                  child: Text('${venue['nombre']} · ${venue['tipo']}'),
                ),
              )
              .toList(),
          validator: (value) =>
              value == null ? 'Elige la instalación del entrenamiento.' : null,
          onChanged: (value) => setState(() => _venueId = value),
        ),
      const SizedBox(height: 12),
      _field(_type, 'Tipo: técnica, físico, táctica…'),
      const SizedBox(height: 12),
      _field(_durationOrDays, 'Duración en minutos', numeric: true),
      const SizedBox(height: 10),
      _dateTimePicker(),
    ],
  );

  Widget _routineFields() => Column(
    children: [
      _playerPicker(),
      const SizedBox(height: 12),
      TextFormField(
        controller: _description,
        minLines: 3,
        maxLines: 6,
        decoration: const InputDecoration(
          labelText: 'Descripción y ejercicios',
        ),
        validator: (value) =>
            (value?.trim().length ?? 0) < 3 ? 'Describe la rutina.' : null,
      ),
      const SizedBox(height: 12),
      _field(_load, 'Carga del 1 al 10', numeric: true),
      const SizedBox(height: 10),
      _datePicker('Inicio', _date, (date) => setState(() => _date = date)),
      const SizedBox(height: 8),
      _datePicker(
        'Fin (opcional)',
        _endDate,
        (date) => setState(() => _endDate = date),
        clearable: true,
      ),
    ],
  );

  Widget _injuryFields() => Column(
    children: [
      _playerPicker(),
      const SizedBox(height: 12),
      _field(_type, 'Tipo de lesión'),
      const SizedBox(height: 12),
      _field(_durationOrDays, 'Días de baja', numeric: true),
      const SizedBox(height: 10),
      _datePicker(
        'Fecha de la lesión',
        _date,
        (date) => setState(() => _date = date),
      ),
      const SizedBox(height: 10),
      TextFormField(
        controller: _observation,
        minLines: 2,
        maxLines: 4,
        decoration: const InputDecoration(
          labelText: 'Observaciones privadas (opcional)',
        ),
      ),
    ],
  );

  Widget _resultFields() => Column(
    children: [
      DropdownButtonFormField<int>(
        initialValue: _matchId,
        decoration: const InputDecoration(labelText: 'Partido pendiente'),
        items: widget.matches
            .where((match) => match['estado'] == 'programado')
            .map(
              (match) => DropdownMenuItem<int>(
                value: match['id_partido'] as int,
                child: Text(
                  '${match['seleccion_local']} vs ${match['seleccion_visita']}',
                ),
              ),
            )
            .toList(),
        validator: (value) =>
            value == null ? 'Selecciona un partido pendiente.' : null,
        onChanged: (value) => setState(() => _matchId = value),
      ),
      const SizedBox(height: 12),
      Row(
        children: [
          Expanded(child: _field(_homeScore, 'Marcador local', numeric: true)),
          const SizedBox(width: 10),
          Expanded(
            child: _field(_awayScore, 'Marcador visitante', numeric: true),
          ),
        ],
      ),
      const SizedBox(height: 16),
      _statisticsFields(optional: false),
    ],
  );

  Widget _statisticsOnlyFields() => Column(
    children: [
      DropdownButtonFormField<int>(
        initialValue: _matchId,
        decoration: const InputDecoration(labelText: 'Partido terminado'),
        items: widget.matches
            .where((match) => match['estado'] == 'finalizado')
            .map(
              (match) => DropdownMenuItem<int>(
                value: match['id_partido'] as int,
                child: Text(
                  '${match['seleccion_local']} vs '
                  '${match['seleccion_visita']} · '
                  '${match['marcador_local']}-${match['marcador_visita']}',
                  overflow: TextOverflow.ellipsis,
                ),
              ),
            )
            .toList(),
        validator: (value) =>
            value == null ? 'Selecciona un partido terminado.' : null,
        onChanged: (value) => setState(() => _matchId = value),
      ),
      const SizedBox(height: 10),
      const Text(
        'Las estadísticas se agregarán al partido sin modificar su marcador.',
      ),
      const SizedBox(height: 10),
      _statisticsFields(optional: true),
    ],
  );

  Widget _statisticsFields({required bool optional}) => Column(
    children: [
      Align(
        alignment: Alignment.centerLeft,
        child: Text(
          'Estadísticas de tu plantilla',
          style: Theme.of(context).textTheme.titleMedium,
        ),
      ),
      const SizedBox(height: 6),
      if (widget.players.isEmpty)
        const Text('No hay jugadores en la plantilla.')
      else
        ...widget.players.map((player) {
          final id = player['id_jugador'] as int;
          return Padding(
            padding: const EdgeInsets.only(top: 10),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  '#${player['numero']} ${player['nombre']}',
                  style: Theme.of(context).textTheme.labelLarge,
                ),
                Wrap(
                  spacing: 8,
                  runSpacing: 4,
                  children: _metrics.entries
                      .map(
                        (metric) => SizedBox(
                          width: 72,
                          child: TextFormField(
                            controller: _statistics[id]![metric.key],
                            keyboardType: const TextInputType.numberWithOptions(
                              decimal: true,
                            ),
                            decoration: InputDecoration(
                              labelText: metric.value,
                              isDense: true,
                            ),
                            validator: (value) {
                              final text = value?.trim() ?? '';
                              if (optional && text.isEmpty) return null;
                              final number = num.tryParse(text);
                              if (number == null || number < 0) {
                                return 'Inválido';
                              }
                              return null;
                            },
                          ),
                        ),
                      )
                      .toList(),
                ),
              ],
            ),
          );
        }),
    ],
  );

  Widget _selectionPicker() => DropdownButtonFormField<int>(
    initialValue: _selectionId,
    decoration: const InputDecoration(labelText: 'Selección'),
    items: widget.selections
        .map(
          (selection) => DropdownMenuItem<int>(
            value: selection['id_seleccion'] as int,
            child: Text(selection['nombre'] as String? ?? 'Selección'),
          ),
        )
        .toList(),
    validator: (value) =>
        value == null ? 'No tienes una selección asignada.' : null,
    onChanged: (value) => setState(() => _selectionId = value),
  );

  Widget _playerPicker() => DropdownButtonFormField<int>(
    initialValue: _playerId,
    decoration: const InputDecoration(labelText: 'Jugador'),
    items: widget.players
        .map(
          (player) => DropdownMenuItem<int>(
            value: player['id_jugador'] as int,
            child: Text('#${player['numero']} ${player['nombre']}'),
          ),
        )
        .toList(),
    validator: (value) => value == null ? 'No hay jugadores activos.' : null,
    onChanged: (value) => setState(() => _playerId = value),
  );

  Widget _dateTimePicker() => Row(
    children: [
      Expanded(
        child: _datePicker(
          'Fecha',
          _date,
          (date) => setState(() => _date = date),
        ),
      ),
      const SizedBox(width: 8),
      OutlinedButton.icon(
        style: OutlinedButton.styleFrom(
          minimumSize: const Size(120, 50),
          padding: const EdgeInsets.symmetric(horizontal: 12),
        ),
        onPressed: () async {
          final time = await showTimePicker(
            context: context,
            initialTime: _time,
          );
          if (time != null) setState(() => _time = time);
        },
        icon: const Icon(Icons.schedule),
        label: Text(_time.format(context)),
      ),
    ],
  );

  Widget _datePicker(
    String label,
    DateTime? value,
    ValueChanged<DateTime> onSelect, {
    bool clearable = false,
  }) => Row(
    children: [
      Expanded(
        child: OutlinedButton.icon(
          onPressed: () async {
            final picked = await showDatePicker(
              context: context,
              initialDate: value ?? DateTime.now(),
              firstDate: DateTime(2020),
              lastDate: DateTime(2100),
            );
            if (picked != null) onSelect(picked);
          },
          icon: const Icon(Icons.calendar_month),
          label: Text(
            value == null
                ? label
                : '$label: ${value.day}/${value.month}/${value.year}',
          ),
        ),
      ),
      if (clearable && value != null)
        IconButton(
          onPressed: () => setState(() => _endDate = null),
          icon: const Icon(Icons.close),
        ),
    ],
  );

  Widget _field(
    TextEditingController controller,
    String label, {
    bool numeric = false,
  }) => TextFormField(
    controller: controller,
    keyboardType: numeric
        ? const TextInputType.numberWithOptions(decimal: true)
        : TextInputType.text,
    decoration: InputDecoration(labelText: label),
    validator: (value) {
      final text = value?.trim() ?? '';
      if (text.isEmpty) return 'Completa este campo.';
      if (numeric && int.tryParse(text) == null) {
        return 'Escribe un número entero.';
      }
      if (numeric && int.parse(text) < 0) {
        return 'El valor no puede ser negativo.';
      }
      return null;
    },
  );

  void _submit() {
    if (!(_form.currentState?.validate() ?? false)) return;
    Map<String, dynamic> result;
    switch (widget.kind) {
      case 'training':
        final start = DateTime(
          _date.year,
          _date.month,
          _date.day,
          _time.hour,
          _time.minute,
        );
        result = {
          'id_seleccion': _selectionId,
          // Con sedes registradas se manda el identificador; sin ellas, el
          // nombre escrito, y la API da de alta la instalación.
          if (widget.venues.isNotEmpty)
            'id_sede': _venueId
          else
            'sede': _venueName.text.trim(),
          'fecha_hora': start.toIso8601String(),
          'tipo': _type.text.trim(),
          'duracion_min': int.parse(_durationOrDays.text),
        };
        break;
      case 'routine':
        result = {
          'id_jugador': _playerId,
          'descripcion': _description.text.trim(),
          'carga': int.parse(_load.text),
          'fecha_inicio': _date.toIso8601String().split('T').first,
          'fecha_fin': _endDate?.toIso8601String().split('T').first,
        };
        break;
      case 'injury':
        result = {
          'id_jugador': _playerId,
          'tipo': _type.text.trim(),
          'fecha': _date.toIso8601String().split('T').first,
          'dias_baja': int.parse(_durationOrDays.text),
          'observacion': _observation.text.trim().isEmpty
              ? null
              : _observation.text.trim(),
        };
        break;
      case 'result':
        final stats = <Map<String, dynamic>>[];
        for (final entry in _statistics.entries) {
          for (final metric in _metrics.keys) {
            final value = num.parse(entry.value[metric]!.text.trim());
            stats.add({
              'id_jugador': entry.key,
              'metrica': metric,
              'valor': value,
            });
          }
        }
        result = {
          'id_partido': _matchId,
          'marcador_local': int.parse(_homeScore.text),
          'marcador_visita': int.parse(_awayScore.text),
          'estadisticas': stats,
        };
        break;
      case 'stats':
        final stats = <Map<String, dynamic>>[];
        for (final entry in _statistics.entries) {
          for (final metric in _metrics.keys) {
            final text = entry.value[metric]!.text.trim();
            if (text.isEmpty) continue;
            stats.add({
              'id_jugador': entry.key,
              'metrica': metric,
              'valor': num.parse(text),
            });
          }
        }
        if (stats.isEmpty) {
          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(
              content: Text('Captura al menos una estadística para guardar.'),
            ),
          );
          return;
        }
        result = {'id_partido': _matchId, 'estadisticas': stats};
        break;
      default:
        return;
    }
    Navigator.pop(context, result);
  }
}

class _EmptyCoachCard extends StatelessWidget {
  const _EmptyCoachCard({required this.message});

  final String message;

  @override
  Widget build(BuildContext context) => Card(
    child: Padding(
      padding: const EdgeInsets.all(18),
      child: Text(
        message,
        style: Theme.of(context).textTheme.bodyMedium
            ?.copyWith(color: UniColors.inkSoft),
      ),
    ),
  );
}
