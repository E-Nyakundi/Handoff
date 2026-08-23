import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:uuid/uuid.dart';

import 'journal_entry_model.dart';
import 'wellbeing_repository.dart';

/// Mirrors `/wellbeing` on the web app: `JournalEntry` CRUD for the
/// text/self-rating fields only (days_date, entry, mood/energy/focus,
/// sleep_hours, went_well, needs_improvement) — media fields are out of
/// scope, see `JournalEntryModel`'s docstring. Same list/create/edit/
/// delete + optimistic-delete pattern as Finance and Routines. Sorted
/// by days_date desc, matching the ViewSet's `get_queryset` ordering.
class WellbeingScreen extends StatefulWidget {
  const WellbeingScreen({super.key, required this.repository});

  final WellbeingRepository repository;

  @override
  State<WellbeingScreen> createState() => _WellbeingScreenState();
}

class _WellbeingScreenState extends State<WellbeingScreen> {
  List<JournalEntryModel>? _entries;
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
    final local = await widget.repository.getLocalEntries();
    if (mounted) setState(() => _entries = local);

    await widget.repository.pullFromServer();

    final refreshed = await widget.repository.getLocalEntries();
    if (mounted) setState(() => _entries = refreshed);
  }

  Future<void> _openForm({JournalEntryModel? existing}) async {
    final result = await showModalBottomSheet<JournalEntryModel>(
      context: context,
      isScrollControlled: true,
      backgroundColor: _slate,
      builder: (context) => _JournalEntryForm(existing: existing),
    );
    if (result == null) return;

    setState(() => _busy = true);
    if (existing == null) {
      await widget.repository.create(result);
    } else {
      await widget.repository.update(result);
    }
    final refreshed = await widget.repository.getLocalEntries();
    if (mounted) {
      setState(() {
        _entries = refreshed;
        _busy = false;
      });
    }
  }

  Future<void> _confirmDelete(JournalEntryModel entry) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: _slate,
        title: const Text('Delete entry?', style: TextStyle(color: Colors.white)),
        content: Text('The journal entry for ${entry.daysDate} will be removed.',
            style: const TextStyle(color: _foregroundMuted)),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
          TextButton(onPressed: () => Navigator.pop(context, true), child: const Text('Delete')),
        ],
      ),
    );
    if (confirmed != true) return;

    setState(() => _busy = true);
    await widget.repository.delete(entry);
    final refreshed = await widget.repository.getLocalEntries();
    if (mounted) {
      setState(() {
        _entries = refreshed;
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
        title: const Text('WellBeing', style: TextStyle(color: Colors.white)),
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
    if (_entries == null) {
      return const Center(child: CircularProgressIndicator(color: _teal));
    }
    if (_entries!.isEmpty) {
      return ListView(
        children: const [
          SizedBox(height: 120),
          Center(
            child: Text('No journal entries yet. Tap + to add one.', style: TextStyle(color: _foregroundMuted)),
          ),
        ],
      );
    }
    return ListView.separated(
      padding: const EdgeInsets.all(16),
      itemCount: _entries!.length,
      separatorBuilder: (_, __) => const SizedBox(height: 8),
      itemBuilder: (context, i) {
        final e = _entries![i];
        return Dismissible(
          key: ValueKey(e.clientId),
          direction: DismissDirection.endToStart,
          background: Container(
            alignment: Alignment.centerRight,
            padding: const EdgeInsets.only(right: 20),
            color: Colors.red.withValues(alpha: 0.15),
            child: const Icon(Icons.delete, color: Colors.redAccent),
          ),
          confirmDismiss: (_) async {
            await _confirmDelete(e);
            return false;
          },
          child: Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(
              color: _slate,
              borderRadius: BorderRadius.circular(8),
              border: Border.all(color: Colors.white.withValues(alpha: 0.08)),
            ),
            child: InkWell(
              onTap: () => _openForm(existing: e),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text(e.daysDate, style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w600)),
                      if (e.goalLog != null)
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                          decoration: BoxDecoration(
                            color: Colors.white.withValues(alpha: 0.06),
                            borderRadius: BorderRadius.circular(4),
                          ),
                          child: const Text('from goal', style: TextStyle(color: _foregroundMuted, fontSize: 10)),
                        ),
                    ],
                  ),
                  if (e.entry != null && e.entry!.isNotEmpty) ...[
                    const SizedBox(height: 6),
                    Text(
                      e.entry!,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(color: Colors.white70, fontSize: 13),
                    ),
                  ],
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      _scaleChip('Mood', e.mood),
                      const SizedBox(width: 6),
                      _scaleChip('Energy', e.energy),
                      const SizedBox(width: 6),
                      _scaleChip('Focus', e.focus),
                      if (e.sleepHours != null && e.sleepHours!.isNotEmpty) ...[
                        const SizedBox(width: 6),
                        Text('${e.sleepHours}h sleep',
                            style: const TextStyle(color: _foregroundMuted, fontSize: 11)),
                      ],
                    ],
                  ),
                ],
              ),
            ),
          ),
        );
      },
    );
  }

  Widget _scaleChip(String label, int? value) {
    if (value == null) return const SizedBox.shrink();
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
      decoration: BoxDecoration(
        color: _teal.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(4),
      ),
      child: Text('$label $value/5', style: const TextStyle(color: _teal, fontSize: 10)),
    );
  }
}

class _JournalEntryForm extends StatefulWidget {
  const _JournalEntryForm({this.existing});

  final JournalEntryModel? existing;

  @override
  State<_JournalEntryForm> createState() => _JournalEntryFormState();
}

class _JournalEntryFormState extends State<_JournalEntryForm> {
  late final TextEditingController _entry;
  late final TextEditingController _sleepHours;
  late final TextEditingController _wentWell;
  late final TextEditingController _needsImprovement;
  late DateTime _daysDate;
  int? _mood;
  int? _energy;
  int? _focus;

  static const _teal = Color(0xFF00D4C8);
  static const _foregroundMuted = Color(0xFF828C93);

  @override
  void initState() {
    super.initState();
    final e = widget.existing;
    _entry = TextEditingController(text: e?.entry ?? '');
    _sleepHours = TextEditingController(text: e?.sleepHours ?? '');
    _wentWell = TextEditingController(text: e?.wentWell ?? '');
    _needsImprovement = TextEditingController(text: e?.needsImprovement ?? '');
    _daysDate = e?.daysDate != null && e!.daysDate.isNotEmpty ? DateTime.tryParse(e.daysDate) ?? DateTime.now() : DateTime.now();
    _mood = e?.mood;
    _energy = e?.energy;
    _focus = e?.focus;
  }

  Future<void> _pickDate() async {
    final picked = await showDatePicker(
      context: context,
      initialDate: _daysDate,
      firstDate: DateTime(2020),
      lastDate: DateTime(2100),
    );
    if (picked != null) setState(() => _daysDate = picked);
  }

  void _save() {
    final now = DateTime.now().toIso8601String();
    final model = JournalEntryModel(
      clientId: widget.existing?.clientId ?? const Uuid().v4(),
      serverId: widget.existing?.serverId,
      daysDate: DateFormat('yyyy-MM-dd').format(_daysDate),
      entry: _entry.text.trim().isEmpty ? null : _entry.text.trim(),
      mood: _mood,
      energy: _energy,
      focus: _focus,
      sleepHours: _sleepHours.text.trim().isEmpty ? null : _sleepHours.text.trim(),
      wentWell: _wentWell.text.trim().isEmpty ? null : _wentWell.text.trim(),
      needsImprovement: _needsImprovement.text.trim().isEmpty ? null : _needsImprovement.text.trim(),
      goalLog: widget.existing?.goalLog,
      updatedAt: now,
      syncVersion: widget.existing?.syncVersion ?? 0,
    );
    Navigator.pop(context, model);
  }

  Widget _scalePicker(String label, int? value, ValueChanged<int?> onChanged) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: const TextStyle(color: _foregroundMuted, fontSize: 12)),
        const SizedBox(height: 4),
        Row(
          children: [1, 2, 3, 4, 5].map((n) {
            final active = value == n;
            return Padding(
              padding: const EdgeInsets.only(right: 6),
              child: InkWell(
                onTap: () => onChanged(active ? null : n),
                child: Container(
                  width: 32,
                  height: 32,
                  alignment: Alignment.center,
                  decoration: BoxDecoration(
                    color: active ? _teal : Colors.transparent,
                    borderRadius: BorderRadius.circular(6),
                    border: Border.all(color: active ? _teal : Colors.white24),
                  ),
                  child: Text('$n',
                      style: TextStyle(color: active ? const Color(0xFF0B0F14) : Colors.white70, fontSize: 12)),
                ),
              ),
            );
          }).toList(),
        ),
      ],
    );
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
            Text(isEdit ? 'Edit journal entry' : 'New journal entry',
                style: const TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w600)),
            const SizedBox(height: 16),
            OutlinedButton(
              onPressed: _pickDate,
              child: Text(DateFormat('yyyy-MM-dd').format(_daysDate)),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _entry,
              maxLines: 3,
              style: const TextStyle(color: Colors.white),
              decoration: const InputDecoration(labelText: 'Entry', labelStyle: TextStyle(color: _foregroundMuted)),
            ),
            const SizedBox(height: 12),
            _scalePicker('Mood', _mood, (v) => setState(() => _mood = v)),
            const SizedBox(height: 10),
            _scalePicker('Energy', _energy, (v) => setState(() => _energy = v)),
            const SizedBox(height: 10),
            _scalePicker('Focus', _focus, (v) => setState(() => _focus = v)),
            const SizedBox(height: 12),
            TextField(
              controller: _sleepHours,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
              style: const TextStyle(color: Colors.white),
              decoration:
                  const InputDecoration(labelText: 'Sleep hours', labelStyle: TextStyle(color: _foregroundMuted)),
            ),
            const SizedBox(height: 8),
            TextField(
              controller: _wentWell,
              maxLines: 2,
              style: const TextStyle(color: Colors.white),
              decoration:
                  const InputDecoration(labelText: 'What went well?', labelStyle: TextStyle(color: _foregroundMuted)),
            ),
            const SizedBox(height: 8),
            TextField(
              controller: _needsImprovement,
              maxLines: 2,
              style: const TextStyle(color: Colors.white),
              decoration: const InputDecoration(
                  labelText: 'What needs improvement?', labelStyle: TextStyle(color: _foregroundMuted)),
            ),
            const SizedBox(height: 16),
            SizedBox(
              width: double.infinity,
              child: FilledButton(
                onPressed: _save,
                style: FilledButton.styleFrom(backgroundColor: _teal, foregroundColor: const Color(0xFF0B0F14)),
                child: Text(isEdit ? 'Save changes' : 'Create entry'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
