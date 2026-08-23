import 'package:flutter/material.dart';
import 'package:uuid/uuid.dart';

import 'routine_model.dart';
import 'routines_repository.dart';

/// Mirrors `/routines` on the web app: full CRUD, list sorted by
/// `start_time`, inline New/Edit form, delete with a confirm dialog
/// (the web page's optimistic-delete-with-restore isn't replicated here
/// since this repository already does a full re-pull after every write,
/// which makes an optimistic local removal redundant rather than faster).
class RoutinesScreen extends StatefulWidget {
  const RoutinesScreen({super.key, required this.repository});

  final RoutinesRepository repository;

  @override
  State<RoutinesScreen> createState() => _RoutinesScreenState();
}

class _RoutinesScreenState extends State<RoutinesScreen> {
  List<RoutineModel>? _routines;
  bool _busy = false;

  static const _night = Color(0xFF0B0F14);
  static const _slate = Color(0xFF151E23);
  static const _teal = Color(0xFF00D4C8);
  static const _foregroundMuted = Color(0xFF828C93);

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final local = await widget.repository.getLocalRoutines();
    if (mounted) setState(() => _routines = local);

    await widget.repository.pullFromServer();

    final refreshed = await widget.repository.getLocalRoutines();
    if (mounted) setState(() => _routines = refreshed);
  }

  String _daySummary(RoutineModel r) {
    final days = r.daysOfWeekList;
    if (r.isWeekend && days.isEmpty) return 'Weekends';
    if (days.length == 7) return 'Every day';
    if (days.isEmpty) return r.isWeekend ? 'Weekends' : 'Weekdays';
    const names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
    return days.map((d) => (d >= 0 && d < 7) ? names[d] : d.toString()).join(', ');
  }

  Future<void> _openForm({RoutineModel? existing}) async {
    final result = await showModalBottomSheet<RoutineModel>(
      context: context,
      isScrollControlled: true,
      backgroundColor: _slate,
      builder: (context) => _RoutineForm(existing: existing),
    );
    if (result == null) return;

    setState(() => _busy = true);
    if (existing == null) {
      await widget.repository.create(result);
    } else {
      await widget.repository.update(result);
    }
    final refreshed = await widget.repository.getLocalRoutines();
    if (mounted) {
      setState(() {
        _routines = refreshed;
        _busy = false;
      });
    }
  }

  Future<void> _confirmDelete(RoutineModel routine) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: _slate,
        title: const Text('Delete routine?', style: TextStyle(color: Colors.white)),
        content: Text('"${routine.name}" will be removed.', style: const TextStyle(color: _foregroundMuted)),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
          TextButton(onPressed: () => Navigator.pop(context, true), child: const Text('Delete')),
        ],
      ),
    );
    if (confirmed != true) return;

    setState(() => _busy = true);
    await widget.repository.delete(routine);
    final refreshed = await widget.repository.getLocalRoutines();
    if (mounted) {
      setState(() {
        _routines = refreshed;
        _busy = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: _night,
      appBar: AppBar(
        backgroundColor: _night,
        elevation: 0,
        title: const Text('Routines', style: TextStyle(color: Colors.white)),
      ),
      floatingActionButton: FloatingActionButton(
        backgroundColor: _teal,
        onPressed: _busy ? null : () => _openForm(),
        child: const Icon(Icons.add, color: _night),
      ),
      body: Stack(
        children: [
          RefreshIndicator(color: _teal, onRefresh: _load, child: _buildBody()),
          if (_busy) const LinearProgressIndicator(color: _teal, minHeight: 2),
        ],
      ),
    );
  }

  Widget _buildBody() {
    if (_routines == null) {
      return const Center(child: CircularProgressIndicator(color: _teal));
    }
    if (_routines!.isEmpty) {
      return ListView(
        children: const [
          SizedBox(height: 120),
          Center(
            child: Text('No routines yet. Tap + to add one.', style: TextStyle(color: _foregroundMuted)),
          ),
        ],
      );
    }
    return ListView.separated(
      padding: const EdgeInsets.all(16),
      itemCount: _routines!.length,
      separatorBuilder: (_, __) => const SizedBox(height: 8),
      itemBuilder: (context, i) {
        final r = _routines![i];
        final timeRange = [r.startTime, r.endTime].where((t) => t != null && t.isNotEmpty).join(' – ');
        return Dismissible(
          key: ValueKey(r.clientId),
          direction: DismissDirection.endToStart,
          background: Container(
            alignment: Alignment.centerRight,
            padding: const EdgeInsets.only(right: 20),
            color: Colors.red.withValues(alpha: 0.15),
            child: const Icon(Icons.delete, color: Colors.redAccent),
          ),
          confirmDismiss: (_) async {
            await _confirmDelete(r);
            return false; // repository/_load drives the actual removal from state
          },
          child: Container(
            decoration: BoxDecoration(
              color: _slate,
              borderRadius: BorderRadius.circular(8),
              border: Border.all(color: Colors.white.withValues(alpha: 0.08)),
            ),
            child: ListTile(
              // Explicit `tileColor: transparent` silences Flutter's
              // "ListTile background color or ink splashes may be
              // invisible" debug warning — it fires because this ListTile
              // sits inside a plain Container (not a Material) carrying
              // its own `_slate` background, so ListTile's own default
              // (unset) tile color has nothing to contrast against. The
              // warning is cosmetic (debug-console only, nothing was
              // actually invisible on-device), but naming the color
              // explicitly is the correct fix rather than suppressing it.
              tileColor: Colors.transparent,
              onTap: () => _openForm(existing: r),
              title: Text(r.name, style: const TextStyle(color: Colors.white)),
              subtitle: Text(
                [if (timeRange.isNotEmpty) timeRange, _daySummary(r)].join(' · '),
                style: const TextStyle(color: _foregroundMuted, fontSize: 12),
              ),
              trailing: const Icon(Icons.chevron_right, color: _foregroundMuted),
            ),
          ),
        );
      },
    );
  }
}

class _RoutineForm extends StatefulWidget {
  const _RoutineForm({this.existing});

  final RoutineModel? existing;

  @override
  State<_RoutineForm> createState() => _RoutineFormState();
}

class _RoutineFormState extends State<_RoutineForm> {
  late final TextEditingController _name;
  late final TextEditingController _instruction;
  TimeOfDay? _startTime;
  TimeOfDay? _endTime;
  bool _isWeekend = false;
  final Set<int> _days = {};

  static const _teal = Color(0xFF00D4C8);
  static const _foregroundMuted = Color(0xFF828C93);
  static const _dayNames = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

  @override
  void initState() {
    super.initState();
    final e = widget.existing;
    _name = TextEditingController(text: e?.name ?? '');
    _instruction = TextEditingController(text: e?.instruction ?? '');
    _isWeekend = e?.isWeekend ?? false;
    _days.addAll(e?.daysOfWeekList ?? const []);
    _startTime = _parseTime(e?.startTime);
    _endTime = _parseTime(e?.endTime);
  }

  TimeOfDay? _parseTime(String? value) {
    if (value == null || value.isEmpty) return null;
    final parts = value.split(':');
    if (parts.length < 2) return null;
    return TimeOfDay(hour: int.tryParse(parts[0]) ?? 0, minute: int.tryParse(parts[1]) ?? 0);
  }

  String? _formatTime(TimeOfDay? t) {
    if (t == null) return null;
    return '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}:00';
  }

  Future<void> _pickTime(bool isStart) async {
    final picked = await showTimePicker(
      context: context,
      initialTime: (isStart ? _startTime : _endTime) ?? TimeOfDay.now(),
    );
    if (picked == null) return;
    setState(() {
      if (isStart) {
        _startTime = picked;
      } else {
        _endTime = picked;
      }
    });
  }

  void _save() {
    if (_name.text.trim().isEmpty) return;
    final now = DateTime.now().toIso8601String();
    final model = RoutineModel(
      clientId: widget.existing?.clientId ?? const Uuid().v4(),
      serverId: widget.existing?.serverId,
      name: _name.text.trim(),
      instruction: _instruction.text.trim().isEmpty ? null : _instruction.text.trim(),
      startTime: _formatTime(_startTime),
      endTime: _formatTime(_endTime),
      isWeekend: _isWeekend,
      daysOfWeek: _days.isEmpty ? null : (_days.toList()..sort()).join(','),
      updatedAt: now,
      syncVersion: widget.existing?.syncVersion ?? 0,
    );
    Navigator.pop(context, model);
  }

  @override
  Widget build(BuildContext context) {
    final isEdit = widget.existing != null;
    return Padding(
      padding: EdgeInsets.only(
        left: 16,
        right: 16,
        top: 16,
        bottom: MediaQuery.of(context).viewInsets.bottom + 16,
      ),
      child: SingleChildScrollView(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(isEdit ? 'Edit routine' : 'New routine',
                style: const TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w600)),
            const SizedBox(height: 16),
            TextField(
              controller: _name,
              style: const TextStyle(color: Colors.white),
              decoration: const InputDecoration(labelText: 'Name', labelStyle: TextStyle(color: _foregroundMuted)),
            ),
            TextField(
              controller: _instruction,
              style: const TextStyle(color: Colors.white),
              decoration: const InputDecoration(
                labelText: 'Instruction (optional)',
                labelStyle: TextStyle(color: _foregroundMuted),
              ),
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton(
                    onPressed: () => _pickTime(true),
                    child: Text(_startTime == null ? 'Start time' : _startTime!.format(context)),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: OutlinedButton(
                    onPressed: () => _pickTime(false),
                    child: Text(_endTime == null ? 'End time' : _endTime!.format(context)),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            Wrap(
              spacing: 6,
              children: List.generate(7, (i) {
                final selected = _days.contains(i);
                return FilterChip(
                  label: Text(_dayNames[i]),
                  selected: selected,
                  selectedColor: _teal.withValues(alpha: 0.3),
                  onSelected: (v) => setState(() => v ? _days.add(i) : _days.remove(i)),
                );
              }),
            ),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              activeThumbColor: _teal,
              title: const Text('Weekend-only', style: TextStyle(color: Colors.white)),
              value: _isWeekend,
              onChanged: (v) => setState(() => _isWeekend = v),
            ),
            // Mirrors the web form's inline warning about the backend's
            // split-row quirk (Routine.save() auto-splits a record if
            // is_weekend=true is combined with a mixed weekday/weekend
            // day set) — surfaced here rather than hidden, same as web.
            if (_isWeekend && _days.any((d) => d < 5))
              const Padding(
                padding: EdgeInsets.only(top: 4),
                child: Text(
                  'Mixing weekend-only with weekday selections may save as two separate routines server-side.',
                  style: TextStyle(color: Colors.orangeAccent, fontSize: 11),
                ),
              ),
            const SizedBox(height: 16),
            SizedBox(
              width: double.infinity,
              child: FilledButton(
                onPressed: _save,
                style: FilledButton.styleFrom(backgroundColor: _teal, foregroundColor: const Color(0xFF0B0F14)),
                child: Text(isEdit ? 'Save changes' : 'Create routine'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
