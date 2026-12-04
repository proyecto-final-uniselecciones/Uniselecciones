import 'package:flutter/services.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../../../app/auth_controller.dart';
import '../../../app/theme.dart';
import '../../matches/presentation/match_schedule_dialog.dart';
import '../../matches/presentation/match_result_dialog.dart';

class InstitutionManagementScreen extends StatefulWidget {
  const InstitutionManagementScreen({super.key});

  @override
  State<InstitutionManagementScreen> createState() =>
      _InstitutionManagementScreenState();
}

class _InstitutionManagementScreenState
    extends State<InstitutionManagementScreen> {
  Map<String, dynamic>? _management;
  String? _error;
  bool _loading = true;
  bool _saving = false;

  List<Map<String, dynamic>> get _selections =>
      (_management?['selecciones'] as List? ?? const [])
          .whereType<Map<String, dynamic>>()
          .toList(growable: false);

  List<Map<String, dynamic>> get _accounts =>
      (_management?['cuentas'] as List? ?? const [])
          .whereType<Map<String, dynamic>>()
          .toList(growable: false);

  List<Map<String, dynamic>> get _matches =>
      (_management?['partidos'] as List? ?? const [])
          .whereType<Map<String, dynamic>>()
          .toList(growable: false);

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
      final data = await context.read<AuthController>().getAuthenticated(
        '/institucion/gestion',
      );
      if (mounted) setState(() => _management = data);
    } on ApiRequestException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } on Exception {
      if (mounted) setState(() => _error = 'No se pudo cargar la información.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _createCoach() async {
    final payload = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (_) => const _CoachSelectionDialog(),
    );
    if (payload == null || !mounted) return;
    final auth = context.read<AuthController>();
    setState(() => _saving = true);
    try {
      final result = await auth.postAuthenticated(
        '/institucion/entrenadores',
        payload,
      );
      if (!mounted) return;
      await _showAccessEmailSent(result);
      await _refresh();
    } on ApiRequestException catch (error) {
      _showMessage(error.message);
    } on Exception {
      _showMessage('No se pudo guardar el entrenador.');
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _createPlayer() async {
    if (_selections.isEmpty) {
      _showMessage('Primero crea una selección con su entrenador.');
      return;
    }
    final payload = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (_) => _PlayerDialog(selections: _selections),
    );
    if (payload == null || !mounted) return;
    final auth = context.read<AuthController>();
    setState(() => _saving = true);
    try {
      final result = await auth.postAuthenticated(
        '/institucion/jugadores',
        payload,
      );
      if (!mounted) return;
      await _showAccessEmailSent(result);
      await _refresh();
    } on ApiRequestException catch (error) {
      _showMessage(error.message);
    } on Exception {
      _showMessage('No se pudo guardar el jugador.');
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _scheduleMatch() async {
    final activeSelections = _selections
        .where((selection) => selection['activa'] == true)
        .toList(growable: false);
    if (activeSelections.isEmpty) {
      _showMessage('Primero crea y activa una selección.');
      return;
    }
    final payload = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (_) => MatchScheduleDialog(selections: _selections),
    );
    if (payload == null || !mounted) return;
    setState(() => _saving = true);
    try {
      await context.read<AuthController>().postAuthenticated(
        '/institucion/partidos',
        payload,
      );
      _showMessage(
        'Partido registrado. Aparecerá en los calendarios de la selección, '
        'su entrenador y sus jugadores.',
      );
      await _refresh();
    } on ApiRequestException catch (error) {
      _showMessage(error.message);
    } on Exception {
      _showMessage('No se pudo programar el partido.');
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _registerMatchResult() async {
    final pendingMatches = _matches
        .where((match) => match['estado'] == 'programado')
        .toList(growable: false);
    if (pendingMatches.isEmpty) {
      _showMessage('No hay partidos pendientes de resultado.');
      return;
    }
    final payload = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (_) => MatchResultDialog(matches: pendingMatches),
    );
    if (payload == null || !mounted) return;
    final matchId = payload.remove('id_partido');
    setState(() => _saving = true);
    try {
      await context.read<AuthController>().putAuthenticated(
        '/institucion/partidos/$matchId/resultado',
        payload,
      );
      _showMessage(
        'Resultado guardado. Ya aparece como terminado para el entrenador y los jugadores.',
      );
      await _refresh();
    } on ApiRequestException catch (error) {
      _showMessage(error.message);
    } on Exception {
      _showMessage('No se pudo guardar el resultado.');
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _setAccountStatus(Map<String, dynamic> account) async {
    final id = account['id_usuario'] as int;
    final active = account['activo'] == true;
    try {
      await context.read<AuthController>().patchAuthenticated(
        '/institucion/cuentas/$id',
        {'activo': !active},
      );
      await _refresh();
    } on ApiRequestException catch (error) {
      _showMessage(error.message);
    } on Exception {
      _showMessage('No se pudo actualizar la cuenta.');
    }
  }

  Future<void> _resetPassword(Map<String, dynamic> account) async {
    final id = account['id_usuario'] as int;
    try {
      final result = await context.read<AuthController>().postAuthenticated(
        '/institucion/cuentas/$id/restablecer-clave',
        const {},
      );
      if (!mounted) return;
      await _showAccessEmailSent({
        ...result,
        'correo': account['correo'] as String? ?? '',
      });
      await _refresh();
    } on ApiRequestException catch (error) {
      _showMessage(error.message);
    } on Exception {
      _showMessage('No se pudo restablecer la contraseña.');
    }
  }

  Future<void> _showAccessEmailSent(Map<String, dynamic> result) async {
    final email = result['correo'] as String? ?? '';
    await showDialog<void>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Acceso enviado'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              result['mensaje'] as String? ?? 'Se envió el correo de acceso.',
            ),
            const SizedBox(height: 16),
            SelectableText('Enviado a: $email'),
            const SizedBox(height: 8),
            const Text(
              'La persona deberá revisar su correo y cambiar la contraseña temporal al iniciar sesión.',
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext),
            child: const Text('Entendido'),
          ),
        ],
      ),
    );
  }

  void _showMessage(String message) {
    if (!mounted) return;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }

  @override
  Widget build(BuildContext context) {
    final width = MediaQuery.sizeOf(context).width;
    final horizontalPadding = width < 600 ? 16.0 : 28.0;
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
        title: const Text('Gestión institucional'),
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
          constraints: const BoxConstraints(maxWidth: 960),
          child: ListView(
            padding: EdgeInsets.fromLTRB(
              horizontalPadding,
              24,
              horizontalPadding,
              36,
            ),
            children: [
              Text(
                'Equipos y cuentas',
                style: Theme.of(context).textTheme.headlineMedium,
              ),
              const SizedBox(height: 6),
              Text(
                'Da de alta a los entrenadores y jugadores de tu universidad. '
                'Las claves temporales se envían al correo registrado.',
                style: Theme.of(context).textTheme.bodyMedium
                    ?.copyWith(color: UniColors.inkSoft),
              ),
              const SizedBox(height: 18),
              Wrap(
                spacing: 12,
                runSpacing: 12,
                children: [
                  FilledButton.icon(
                    onPressed: _saving ? null : _createCoach,
                    icon: const Icon(Icons.sports),
                    label: const Text('Entrenador y selección'),
                  ),
                  OutlinedButton.icon(
                    onPressed: _saving ? null : _createPlayer,
                    icon: const Icon(Icons.person_add_alt_1),
                    label: const Text('Dar de alta jugador'),
                  ),
                  OutlinedButton.icon(
                    onPressed:
                        _saving ||
                            !_selections.any(
                              (selection) => selection['activa'] == true,
                            )
                        ? null
                        : _scheduleMatch,
                    icon: const Icon(Icons.event_available_outlined),
                    label: const Text('Programar partido'),
                  ),
                  OutlinedButton.icon(
                    onPressed:
                        _saving ||
                            !_matches.any(
                              (match) => match['estado'] == 'programado',
                            )
                        ? null
                        : _registerMatchResult,
                    icon: const Icon(Icons.scoreboard_outlined),
                    label: const Text('Registrar resultado'),
                  ),
                ],
              ),
              if (_saving) ...[
                const SizedBox(height: 14),
                const LinearProgressIndicator(),
              ],
              const SizedBox(height: 28),
              _SectionHeading(
                icon: Icons.sports_basketball,
                title: 'Selecciones',
                count: _selections.length,
              ),
              const SizedBox(height: 10),
              if (_loading)
                const Center(
                  child: Padding(
                    padding: EdgeInsets.all(24),
                    child: CircularProgressIndicator(),
                  ),
                )
              else if (_error != null)
                _ErrorCard(message: _error!, onRetry: _refresh)
              else if (_selections.isEmpty)
                const _EmptyCard(
                  message: 'Aún no hay selecciones. Crea un entrenador para iniciar una.',
                )
              else
                _selectionGrid(),
              const SizedBox(height: 28),
              _SectionHeading(
                icon: Icons.manage_accounts_outlined,
                title: 'Cuentas de equipo',
                count: _accounts.length,
              ),
              const SizedBox(height: 10),
              if (!_loading && _accounts.isEmpty)
                const _EmptyCard(
                  message: 'Los entrenadores y jugadores aparecerán aquí.',
                ),
              if (!_loading) ..._accounts.map(_accountCard),
            ],
          ),
        ),
      ),
    );
  }

  Widget _selectionCard(Map<String, dynamic> selection) {
    final rama = selection['rama'] == 'F' ? 'Femenil' : 'Varonil';
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: ListTile(
        leading: const CircleAvatar(
          backgroundColor: Color(0x1AD42A3C),
          child: Icon(Icons.sports_basketball, color: UniColors.red),
        ),
        title: Text(selection['nombre'] as String? ?? 'Selección'),
        subtitle: Text(
          '$rama · Entrenador: ${selection['entrenador'] ?? 'Sin asignar'} · '
          '${selection['jugadores'] ?? 0} jugadores',
        ),
        trailing: Icon(
          selection['activa'] == true ? Icons.check_circle : Icons.pause_circle,
          color: selection['activa'] == true
              ? UniColors.green
              : UniColors.inkSoft,
        ),
      ),
    );
  }

  Widget _selectionGrid() => LayoutBuilder(
    builder: (context, constraints) {
      final ordered = <Map<String, dynamic>>[];
      final male = _selections.where((selection) => selection['rama'] == 'M');
      final female = _selections.where((selection) => selection['rama'] == 'F');
      if (male.isNotEmpty) ordered.add(male.first);
      if (female.isNotEmpty) ordered.add(female.first);
      final firstIds = ordered
          .map((selection) => selection['id_seleccion'])
          .toSet();
      ordered.addAll(
        _selections.where(
          (selection) => !firstIds.contains(selection['id_seleccion']),
        ),
      );
      final columns = constraints.maxWidth >= 560 ? 2 : 1;
      final cardWidth = (constraints.maxWidth - (columns - 1) * 10) / columns;
      return Wrap(
        spacing: 10,
        runSpacing: 10,
        children: ordered
            .map(
              (selection) =>
                  SizedBox(width: cardWidth, child: _selectionCard(selection)),
            )
            .toList(),
      );
    },
  );

  Widget _accountCard(Map<String, dynamic> account) {
    final active = account['activo'] == true;
    final role = switch (account['rol']) {
      'entrenador' => 'Entrenador',
      'jugador' => 'Jugador',
      _ => 'Cuenta',
    };
    final id = account['id_usuario'] as int;
    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: ListTile(
        leading: CircleAvatar(
          backgroundColor: active
              ? UniColors.navy800.withValues(alpha: 0.08)
              : UniColors.red.withValues(alpha: 0.10),
          child: Icon(
            account['rol'] == 'entrenador' ? Icons.sports : Icons.person,
            color: active ? UniColors.navy800 : UniColors.redDark,
          ),
        ),
        title: Text(account['nombre_completo'] as String? ?? 'Cuenta'),
        subtitle: Text(
          '$role · ${account['correo'] ?? ''} · ${active ? 'Activa' : 'Desactivada'}',
        ),
        isThreeLine: true,
        trailing: PopupMenuButton<String>(
          tooltip: 'Acciones de cuenta',
          onSelected: (action) {
            if (action == 'toggle') _setAccountStatus(account);
            if (action == 'reset') _resetPassword(account);
          },
          itemBuilder: (_) => [
            PopupMenuItem(
              value: 'toggle',
              child: Text(active ? 'Desactivar cuenta' : 'Activar cuenta'),
            ),
            if (active)
              const PopupMenuItem(
                value: 'reset',
                child: Text('Generar contraseña nueva'),
              ),
          ],
          child: const Padding(
            padding: EdgeInsets.all(10),
            child: Icon(Icons.more_vert),
          ),
        ),
        onTap: () => _showMessage('ID de cuenta: $id'),
      ),
    );
  }
}

class _SectionHeading extends StatelessWidget {
  const _SectionHeading({
    required this.icon,
    required this.title,
    required this.count,
  });

  final IconData icon;
  final String title;
  final int count;

  @override
  Widget build(BuildContext context) => Row(
    children: [
      Icon(icon, color: UniColors.red),
      const SizedBox(width: 9),
      Expanded(
        child: Text(title, style: Theme.of(context).textTheme.titleLarge),
      ),
      Chip(label: Text('$count')),
    ],
  );
}

class _EmptyCard extends StatelessWidget {
  const _EmptyCard({required this.message});

  final String message;

  @override
  Widget build(BuildContext context) => Card(
    child: Padding(
      padding: const EdgeInsets.all(18),
      child: Text(message, style: Theme.of(context).textTheme.bodyMedium),
    ),
  );
}

class _ErrorCard extends StatelessWidget {
  const _ErrorCard({required this.message, required this.onRetry});

  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) => Card(
    child: ListTile(
      leading: const Icon(Icons.error_outline, color: UniColors.redDark),
      title: Text(message),
      trailing: IconButton(onPressed: onRetry, icon: const Icon(Icons.refresh)),
    ),
  );
}

class _CoachSelectionDialog extends StatefulWidget {
  const _CoachSelectionDialog();

  @override
  State<_CoachSelectionDialog> createState() => _CoachSelectionDialogState();
}

class _CoachSelectionDialogState extends State<_CoachSelectionDialog> {
  final _formKey = GlobalKey<FormState>();
  final _name = TextEditingController();
  final _email = TextEditingController();
  final _team = TextEditingController();
  String _branch = 'M';

  @override
  void dispose() {
    _name.dispose();
    _email.dispose();
    _team.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Crear entrenador y selección'),
    content: SizedBox(
      width: 460,
      child: Form(
        key: _formKey,
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              _requiredField(_name, 'Nombre completo', Icons.person_outline),
              const SizedBox(height: 12),
              _requiredField(
                _email,
                'Correo de acceso',
                Icons.alternate_email,
                email: true,
              ),
              const SizedBox(height: 12),
              _requiredField(_team, 'Nombre de la selección', Icons.groups),
              const SizedBox(height: 12),
              DropdownButtonFormField<String>(
                initialValue: _branch,
                decoration: const InputDecoration(
                  labelText: 'Rama',
                  prefixIcon: Icon(Icons.wc),
                ),
                items: const [
                  DropdownMenuItem(value: 'M', child: Text('Varonil')),
                  DropdownMenuItem(value: 'F', child: Text('Femenil')),
                ],
                onChanged: (value) => setState(() => _branch = value ?? 'M'),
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
        onPressed: () {
          if (!(_formKey.currentState?.validate() ?? false)) return;
          Navigator.pop(context, {
            'nombre_completo': _name.text.trim(),
            'correo': _email.text.trim(),
            'nombre_seleccion': _team.text.trim(),
            'rama': _branch,
          });
        },
        child: const Text('Crear'),
      ),
    ],
  );
}

class _PlayerDialog extends StatefulWidget {
  const _PlayerDialog({required this.selections});

  final List<Map<String, dynamic>> selections;

  @override
  State<_PlayerDialog> createState() => _PlayerDialogState();
}

class _PlayerDialogState extends State<_PlayerDialog> {
  final _formKey = GlobalKey<FormState>();
  final _name = TextEditingController();
  final _email = TextEditingController();
  final _number = TextEditingController();
  final _studentId = TextEditingController();
  final _phone = TextEditingController();
  final _emergency = TextEditingController();
  final _blood = TextEditingController();
  final _allergies = TextEditingController();
  int? _selectionId;
  String _position = 'base';
  DateTime? _birthDate;

  @override
  void dispose() {
    _name.dispose();
    _email.dispose();
    _number.dispose();
    _studentId.dispose();
    _phone.dispose();
    _emergency.dispose();
    _blood.dispose();
    _allergies.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Alta de jugador'),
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
                decoration: const InputDecoration(labelText: 'Selección'),
                items: widget.selections
                    .where((team) => team['activa'] == true)
                    .map(
                      (team) => DropdownMenuItem<int>(
                        value: team['id_seleccion'] as int,
                        child: Text(
                          '${team['nombre']} · ${team['rama'] == 'F' ? 'Femenil' : 'Varonil'}',
                        ),
                      ),
                    )
                    .toList(),
                validator: (value) =>
                    value == null ? 'Selecciona un equipo.' : null,
                onChanged: (value) => setState(() => _selectionId = value),
              ),
              const SizedBox(height: 12),
              _requiredField(_name, 'Nombre completo', Icons.person_outline),
              const SizedBox(height: 12),
              _requiredField(
                _email,
                'Correo institucional',
                Icons.alternate_email,
                email: true,
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: _requiredField(
                      _number,
                      'Dorsal (0–99)',
                      Icons.numbers,
                      number: true,
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: DropdownButtonFormField<String>(
                      initialValue: _position,
                      decoration: const InputDecoration(labelText: 'Posición'),
                      items: const [
                        DropdownMenuItem(value: 'base', child: Text('Base')),
                        DropdownMenuItem(
                          value: 'escolta',
                          child: Text('Escolta'),
                        ),
                        DropdownMenuItem(value: 'alero', child: Text('Alero')),
                        DropdownMenuItem(
                          value: 'ala_pivot',
                          child: Text('Ala-pívot'),
                        ),
                        DropdownMenuItem(value: 'pivot', child: Text('Pívot')),
                      ],
                      onChanged: (value) =>
                          setState(() => _position = value ?? 'base'),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              _requiredField(_studentId, 'Matrícula', Icons.badge_outlined),
              const SizedBox(height: 12),
              OutlinedButton.icon(
                onPressed: _chooseBirthDate,
                icon: const Icon(Icons.calendar_month),
                label: Text(
                  _birthDate == null
                      ? 'Fecha de nacimiento (opcional)'
                      : 'Nacimiento: ${_birthDate!.day}/${_birthDate!.month}/${_birthDate!.year}',
                ),
              ),
              const SizedBox(height: 12),
              _optionalField(_phone, 'Teléfono', Icons.phone_outlined),
              const SizedBox(height: 12),
              _optionalField(
                _emergency,
                'Contacto de emergencia',
                Icons.contact_emergency_outlined,
              ),
              const SizedBox(height: 12),
              _optionalField(
                _blood,
                'Tipo de sangre',
                Icons.bloodtype_outlined,
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: _allergies,
                maxLines: 2,
                decoration: const InputDecoration(
                  labelText: 'Alergias (opcional)',
                  prefixIcon: Icon(Icons.medical_information_outlined),
                ),
              ),
              const SizedBox(height: 8),
              Text(
                'Los datos personales y médicos se guardan cifrados.',
                style: Theme.of(context).textTheme.bodySmall
                    ?.copyWith(color: UniColors.inkSoft),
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
        onPressed: () {
          if (!(_formKey.currentState?.validate() ?? false)) return;
          Navigator.pop(context, {
            'id_seleccion': _selectionId,
            'nombre_completo': _name.text.trim(),
            'correo': _email.text.trim(),
            'numero': int.parse(_number.text.trim()),
            'posicion': _position,
            'matricula': _studentId.text.trim(),
            'fecha_nacimiento': _birthDate?.toIso8601String().split('T').first,
            'telefono': _optional(_phone),
            'contacto_emergencia': _optional(_emergency),
            'tipo_sangre': _optional(_blood),
            'alergias': _optional(_allergies),
          });
        },
        child: const Text('Crear jugador'),
      ),
    ],
  );

  Future<void> _chooseBirthDate() async {
    final today = DateTime.now();
    final date = await showDatePicker(
      context: context,
      initialDate: _birthDate ?? DateTime(today.year - 18),
      firstDate: DateTime(1900),
      lastDate: today,
    );
    if (date != null) setState(() => _birthDate = date);
  }
}

Widget _requiredField(
  TextEditingController controller,
  String label,
  IconData icon, {
  bool email = false,
  bool number = false,
}) => TextFormField(
  controller: controller,
  keyboardType: email
      ? TextInputType.emailAddress
      : number
      ? TextInputType.number
      : TextInputType.text,
  inputFormatters: number ? [FilteringTextInputFormatter.digitsOnly] : null,
  decoration: InputDecoration(labelText: label, prefixIcon: Icon(icon)),
  validator: (value) {
    final text = value?.trim() ?? '';
    if (text.isEmpty) return 'Completa este campo.';
    if (email && !RegExp(r'^[^\s@]+@[^\s@]+\.[^\s@]+$').hasMatch(text)) {
      return 'Escribe un correo válido.';
    }
    if (number) {
      final parsed = int.tryParse(text);
      if (parsed == null || parsed < 0 || parsed > 99) return 'Usa 0 a 99.';
    }
    return null;
  },
);

Widget _optionalField(
  TextEditingController controller,
  String label,
  IconData icon,
) => TextFormField(
  controller: controller,
  decoration: InputDecoration(labelText: label, prefixIcon: Icon(icon)),
);

String? _optional(TextEditingController controller) {
  final value = controller.text.trim();
  return value.isEmpty ? null : value;
}
