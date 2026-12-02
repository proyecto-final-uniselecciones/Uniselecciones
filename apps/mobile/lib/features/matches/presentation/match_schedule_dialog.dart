import 'package:material_ui/material_ui.dart';

class MatchScheduleDialog extends StatefulWidget {
  const MatchScheduleDialog({required this.selections, super.key});

  final List<Map<String, dynamic>> selections;

  @override
  State<MatchScheduleDialog> createState() => _MatchScheduleDialogState();
}

class _MatchScheduleDialogState extends State<MatchScheduleDialog> {
  final _formKey = GlobalKey<FormState>();
  final _localTeam = TextEditingController();
  final _visitorTeam = TextEditingController();
  final _place = TextEditingController();
  final _localScore = TextEditingController();
  final _visitorScore = TextEditingController();
  late DateTime _date;
  int? _selectionId;
  String _state = 'programado';
  TimeOfDay _time = const TimeOfDay(hour: 18, minute: 0);

  List<Map<String, dynamic>> get _activeSelections => widget.selections
      .where((selection) => selection['activa'] == true)
      .toList(growable: false);

  @override
  void initState() {
    super.initState();
    _date = DateTime.now().add(const Duration(days: 1));
    if (_activeSelections.length == 1) {
      _selectionId = _activeSelections.single['id_seleccion'] as int;
    }
  }

  @override
  void dispose() {
    _localTeam.dispose();
    _visitorTeam.dispose();
    _place.dispose();
    _localScore.dispose();
    _visitorScore.dispose();
    super.dispose();
  }

  Future<void> _chooseDate() async {
    final today = DateTime.now();
    final selected = await showDatePicker(
      context: context,
      initialDate: _date,
      firstDate: _state == 'finalizado'
          ? DateTime(2000)
          : DateTime(today.year, today.month, today.day),
      lastDate: DateTime(today.year + 5, 12, 31),
    );
    if (selected != null && mounted) setState(() => _date = selected);
  }

  Future<void> _chooseTime() async {
    final selected = await showTimePicker(context: context, initialTime: _time);
    if (selected != null && mounted) setState(() => _time = selected);
  }

  String _dateLabel() =>
      '${_date.day.toString().padLeft(2, '0')}/'
      '${_date.month.toString().padLeft(2, '0')}/${_date.year}';

  String _timeLabel() =>
      '${_time.hour.toString().padLeft(2, '0')}:'
      '${_time.minute.toString().padLeft(2, '0')}';

  String? _requiredText(String? value, String label) =>
      (value == null || value.trim().length < 2) ? 'Escribe $label.' : null;

  String? _teamValidator(String? value, String otherTeam, String label) {
    final requiredError = _requiredText(value, label);
    if (requiredError != null) return requiredError;
    if (value!.trim().toLowerCase() == otherTeam.trim().toLowerCase()) {
      return 'Los equipos deben ser distintos.';
    }
    return null;
  }

  String? _scoreValidator(String? value) {
    final score = int.tryParse(value?.trim() ?? '');
    if (score == null || score < 0 || score > 999) {
      return 'Usa un marcador entre 0 y 999.';
    }
    return null;
  }

  void _save() {
    if (!(_formKey.currentState?.validate() ?? false) || _selectionId == null) {
      return;
    }
    final scheduledAt = DateTime(
      _date.year,
      _date.month,
      _date.day,
      _time.hour,
      _time.minute,
    );
    if (_state == 'finalizado' && scheduledAt.isAfter(DateTime.now())) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Un partido terminado debe tener fecha y hora pasadas.',
          ),
        ),
      );
      return;
    }
    Navigator.pop(context, {
      'id_seleccion': _selectionId,
      'equipo_local': _localTeam.text.trim(),
      'equipo_visitante': _visitorTeam.text.trim(),
      'fecha_hora': scheduledAt.toIso8601String(),
      'lugar': _place.text.trim(),
      'estado': _state,
      if (_state == 'finalizado') ...{
        'marcador_local': int.parse(_localScore.text.trim()),
        'marcador_visita': int.parse(_visitorScore.text.trim()),
      },
    });
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Registrar partido'),
    content: SizedBox(
      width: 500,
      child: Form(
        key: _formKey,
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              DropdownButtonFormField<int>(
                initialValue: _selectionId,
                decoration: const InputDecoration(
                  labelText: 'Selección',
                  prefixIcon: Icon(Icons.sports_basketball),
                ),
                items: _activeSelections
                    .map(
                      (selection) => DropdownMenuItem<int>(
                        value: selection['id_seleccion'] as int,
                        child: Text(
                          '${selection['nombre']} · '
                          '${selection['rama'] == 'F' ? 'Femenil' : 'Varonil'}',
                        ),
                      ),
                    )
                    .toList(),
                validator: (value) =>
                    value == null ? 'Selecciona una selección.' : null,
                onChanged: (value) {
                  setState(() {
                    _selectionId = value;
                    _localScore.clear();
                    _visitorScore.clear();
                  });
                },
              ),
              const SizedBox(height: 4),
              const Align(
                alignment: Alignment.centerLeft,
                child: Text(
                  'Equipo 1 aparecerá a la izquierda como local; equipo 2, a la derecha como visitante.',
                ),
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: _localTeam,
                maxLength: 120,
                textCapitalization: TextCapitalization.words,
                decoration: const InputDecoration(
                  labelText: 'Equipo 1 · Local',
                  prefixIcon: Icon(Icons.groups_outlined),
                ),
                validator: (value) => _teamValidator(
                  value,
                  _visitorTeam.text,
                  'el nombre del equipo local',
                ),
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: _visitorTeam,
                maxLength: 120,
                textCapitalization: TextCapitalization.words,
                decoration: const InputDecoration(
                  labelText: 'Equipo 2 · Visitante',
                  prefixIcon: Icon(Icons.groups_outlined),
                ),
                validator: (value) => _teamValidator(
                  value,
                  _localTeam.text,
                  'el nombre del equipo visitante',
                ),
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: _place,
                maxLength: 160,
                textCapitalization: TextCapitalization.words,
                decoration: const InputDecoration(
                  labelText: 'Lugar',
                  prefixIcon: Icon(Icons.place_outlined),
                ),
                validator: (value) => _requiredText(value, 'el lugar'),
              ),
              const SizedBox(height: 12),
              DropdownButtonFormField<String>(
                initialValue: _state,
                decoration: const InputDecoration(
                  labelText: 'Estado del partido',
                  prefixIcon: Icon(Icons.flag_outlined),
                ),
                items: const [
                  DropdownMenuItem(
                    value: 'programado',
                    child: Text('Pendiente'),
                  ),
                  DropdownMenuItem(
                    value: 'finalizado',
                    child: Text('Terminado'),
                  ),
                ],
                onChanged: (value) {
                  if (value == null) return;
                  setState(() {
                    _state = value;
                    if (_state == 'programado' &&
                        _date.isBefore(DateTime.now())) {
                      _date = DateTime.now().add(const Duration(days: 1));
                    }
                  });
                },
              ),
              if (_state == 'finalizado') ...[
                const SizedBox(height: 12),
                Align(
                  alignment: Alignment.centerLeft,
                  child: Text(
                    'El marcador local corresponde al equipo 1 (izquierda); '
                    'el visitante corresponde al equipo 2 (derecha).',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: TextFormField(
                        controller: _localScore,
                        keyboardType: TextInputType.number,
                        decoration: const InputDecoration(
                          labelText: 'Marcador local',
                        ),
                        validator: _scoreValidator,
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: TextFormField(
                        controller: _visitorScore,
                        keyboardType: TextInputType.number,
                        decoration: const InputDecoration(
                          labelText: 'Marcador visitante',
                        ),
                        validator: _scoreValidator,
                      ),
                    ),
                  ],
                ),
              ],
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: OutlinedButton.icon(
                      onPressed: _chooseDate,
                      icon: const Icon(Icons.calendar_month_outlined),
                      label: Text(_dateLabel()),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: OutlinedButton.icon(
                      onPressed: _chooseTime,
                      icon: const Icon(Icons.schedule),
                      label: Text(_timeLabel()),
                    ),
                  ),
                ],
              ),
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
        onPressed: _save,
        child: Text(
          _state == 'finalizado'
              ? 'Guardar partido terminado'
              : 'Programar partido',
        ),
      ),
    ],
  );
}
