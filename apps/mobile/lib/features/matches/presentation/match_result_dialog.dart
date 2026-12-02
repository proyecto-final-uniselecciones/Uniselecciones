import 'package:material_ui/material_ui.dart';

class MatchResultDialog extends StatefulWidget {
  const MatchResultDialog({required this.matches, super.key});

  final List<Map<String, dynamic>> matches;

  @override
  State<MatchResultDialog> createState() => _MatchResultDialogState();
}

class _MatchResultDialogState extends State<MatchResultDialog> {
  final _formKey = GlobalKey<FormState>();
  final _localScore = TextEditingController();
  final _visitorScore = TextEditingController();
  int? _matchId;

  List<Map<String, dynamic>> get _pendingMatches => widget.matches
      .where((match) => match['estado'] == 'programado')
      .toList(growable: false);

  Map<String, dynamic>? get _selectedMatch {
    for (final match in _pendingMatches) {
      if (match['id_partido'] == _matchId) return match;
    }
    return null;
  }

  @override
  void initState() {
    super.initState();
    if (_pendingMatches.isNotEmpty) {
      _matchId = _pendingMatches.first['id_partido'] as int;
    }
  }

  @override
  void dispose() {
    _localScore.dispose();
    _visitorScore.dispose();
    super.dispose();
  }

  String? _validateScore(String? value) {
    final score = int.tryParse(value?.trim() ?? '');
    if (score == null || score < 0 || score > 999) {
      return 'Ingresa un marcador de 0 a 999.';
    }
    return null;
  }

  void _save() {
    if (!(_formKey.currentState?.validate() ?? false) ||
        _selectedMatch == null) {
      return;
    }
    Navigator.pop(context, {
      'id_partido': _matchId,
      'marcador_local': int.parse(_localScore.text.trim()),
      'marcador_visita': int.parse(_visitorScore.text.trim()),
    });
  }

  @override
  Widget build(BuildContext context) {
    final localName =
        _selectedMatch?['seleccion_local'] as String? ?? 'Equipo local';
    final visitorName =
        _selectedMatch?['seleccion_visita'] as String? ?? 'Equipo visitante';

    return AlertDialog(
      title: const Text('Registrar resultado'),
      content: SizedBox(
        width: 500,
        child: Form(
          key: _formKey,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              DropdownButtonFormField<int>(
                initialValue: _matchId,
                decoration: const InputDecoration(
                  labelText: 'Partido pendiente',
                  prefixIcon: Icon(Icons.sports_basketball),
                ),
                items: _pendingMatches
                    .map(
                      (match) => DropdownMenuItem<int>(
                        value: match['id_partido'] as int,
                        child: Text(
                          '${match['seleccion_local']} vs '
                          '${match['seleccion_visita']}',
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    )
                    .toList(),
                validator: (value) =>
                    value == null ? 'Selecciona un partido pendiente.' : null,
                onChanged: (value) {
                  setState(() {
                    _matchId = value;
                    _localScore.clear();
                    _visitorScore.clear();
                  });
                },
              ),
              const SizedBox(height: 8),
              Align(
                alignment: Alignment.centerLeft,
                child: Text(
                  'Local: $localName · Visitante: $visitorName',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ),
              const SizedBox(height: 10),
              Row(
                children: [
                  Expanded(
                    child: TextFormField(
                      controller: _localScore,
                      keyboardType: TextInputType.number,
                      decoration: const InputDecoration(
                        labelText: 'Marcador local',
                      ),
                      validator: _validateScore,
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
                      validator: _validateScore,
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('Cancelar'),
        ),
        FilledButton(onPressed: _save, child: const Text('Guardar resultado')),
      ],
    );
  }
}
