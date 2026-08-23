import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:uuid/uuid.dart';

import 'financial_goal_model.dart';
import 'finance_repository.dart';

/// Mirrors `/finance` on the web app: `FinancialGoal` CRUD (targets
/// only — not the separate M-Pesa statement ingestion pipeline, which
/// stays out of scope for both clients per the build plan). Flat
/// progress bar per goal, current/target amounts shown in a monospace
/// style (matches the web app's `font-mono` for numeric values).
class FinanceScreen extends StatefulWidget {
  const FinanceScreen({super.key, required this.repository});

  final FinanceRepository repository;

  @override
  State<FinanceScreen> createState() => _FinanceScreenState();
}

class _FinanceScreenState extends State<FinanceScreen> {
  List<FinancialGoalModel>? _goals;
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
    final local = await widget.repository.getLocalGoals();
    if (mounted) setState(() => _goals = local);

    await widget.repository.pullFromServer();

    final refreshed = await widget.repository.getLocalGoals();
    if (mounted) setState(() => _goals = refreshed);
  }

  Future<void> _openForm({FinancialGoalModel? existing}) async {
    final result = await showModalBottomSheet<FinancialGoalModel>(
      context: context,
      isScrollControlled: true,
      backgroundColor: _slate,
      builder: (context) => _FinancialGoalForm(existing: existing),
    );
    if (result == null) return;

    setState(() => _busy = true);
    if (existing == null) {
      await widget.repository.create(result);
    } else {
      await widget.repository.update(result);
    }
    final refreshed = await widget.repository.getLocalGoals();
    if (mounted) {
      setState(() {
        _goals = refreshed;
        _busy = false;
      });
    }
  }

  Future<void> _confirmDelete(FinancialGoalModel goal) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: _slate,
        title: const Text('Delete goal?', style: TextStyle(color: Colors.white)),
        content: Text('"${goal.name}" will be removed.', style: const TextStyle(color: _foregroundMuted)),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
          TextButton(onPressed: () => Navigator.pop(context, true), child: const Text('Delete')),
        ],
      ),
    );
    if (confirmed != true) return;

    setState(() => _busy = true);
    await widget.repository.delete(goal);
    final refreshed = await widget.repository.getLocalGoals();
    if (mounted) {
      setState(() {
        _goals = refreshed;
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
        title: const Text('Finance', style: TextStyle(color: Colors.white)),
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
    if (_goals == null) {
      return const Center(child: CircularProgressIndicator(color: _teal));
    }
    if (_goals!.isEmpty) {
      return ListView(
        children: const [
          SizedBox(height: 120),
          Center(
            child: Text('No financial goals yet. Tap + to add one.', style: TextStyle(color: _foregroundMuted)),
          ),
        ],
      );
    }
    final currency = NumberFormat.currency(symbol: 'KES ', decimalDigits: 0);
    return ListView.separated(
      padding: const EdgeInsets.all(16),
      itemCount: _goals!.length,
      separatorBuilder: (_, __) => const SizedBox(height: 8),
      itemBuilder: (context, i) {
        final g = _goals![i];
        final pct = (g.progressPercentage ?? 0).clamp(0, 100).toDouble();
        final target = double.tryParse(g.targetAmount) ?? 0;
        final current = double.tryParse(g.currentAmount) ?? 0;
        return Dismissible(
          key: ValueKey(g.clientId),
          direction: DismissDirection.endToStart,
          background: Container(
            alignment: Alignment.centerRight,
            padding: const EdgeInsets.only(right: 20),
            color: Colors.red.withValues(alpha: 0.15),
            child: const Icon(Icons.delete, color: Colors.redAccent),
          ),
          confirmDismiss: (_) async {
            await _confirmDelete(g);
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
              onTap: () => _openForm(existing: g),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Expanded(
                        child: Text(g.name,
                            style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w600)),
                      ),
                      if (g.category != null)
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                          decoration: BoxDecoration(
                            color: Colors.white.withValues(alpha: 0.06),
                            borderRadius: BorderRadius.circular(4),
                          ),
                          child: Text(g.category!.replaceAll('_', ' '),
                              style: const TextStyle(color: _foregroundMuted, fontSize: 10)),
                        ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  ClipRRect(
                    borderRadius: BorderRadius.circular(4),
                    child: LinearProgressIndicator(
                      value: pct / 100,
                      minHeight: 6,
                      backgroundColor: Colors.white.withValues(alpha: 0.08),
                      valueColor: const AlwaysStoppedAnimation(_teal),
                    ),
                  ),
                  const SizedBox(height: 6),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text(
                        '${currency.format(current)} / ${currency.format(target)}',
                        style: const TextStyle(
                          color: Colors.white70,
                          fontSize: 12,
                          fontFeatures: [FontFeature.tabularFigures()],
                        ),
                      ),
                      Text('${pct.toStringAsFixed(0)}%',
                          style: const TextStyle(color: _foregroundMuted, fontSize: 11)),
                    ],
                  ),
                  if (g.targetDate != null && g.targetDate!.isNotEmpty) ...[
                    const SizedBox(height: 4),
                    Text('Target: ${g.targetDate}', style: const TextStyle(color: _foregroundMuted, fontSize: 11)),
                  ],
                ],
              ),
            ),
          ),
        );
      },
    );
  }
}

class _FinancialGoalForm extends StatefulWidget {
  const _FinancialGoalForm({this.existing});

  final FinancialGoalModel? existing;

  @override
  State<_FinancialGoalForm> createState() => _FinancialGoalFormState();
}

class _FinancialGoalFormState extends State<_FinancialGoalForm> {
  late final TextEditingController _name;
  late final TextEditingController _targetAmount;
  late final TextEditingController _currentAmount;
  String? _category;
  DateTime? _targetDate;

  static const _teal = Color(0xFF00D4C8);
  static const _foregroundMuted = Color(0xFF828C93);

  @override
  void initState() {
    super.initState();
    final e = widget.existing;
    _name = TextEditingController(text: e?.name ?? '');
    _targetAmount = TextEditingController(text: e?.targetAmount ?? '');
    _currentAmount = TextEditingController(text: e?.currentAmount ?? '0');
    _category = e?.category;
    _targetDate = e?.targetDate != null && e!.targetDate!.isNotEmpty ? DateTime.tryParse(e.targetDate!) : null;
  }

  Future<void> _pickDate() async {
    final picked = await showDatePicker(
      context: context,
      initialDate: _targetDate ?? DateTime.now(),
      firstDate: DateTime(2020),
      lastDate: DateTime(2100),
    );
    if (picked != null) setState(() => _targetDate = picked);
  }

  void _save() {
    if (_name.text.trim().isEmpty || _targetAmount.text.trim().isEmpty) return;
    final now = DateTime.now().toIso8601String();
    final model = FinancialGoalModel(
      clientId: widget.existing?.clientId ?? const Uuid().v4(),
      serverId: widget.existing?.serverId,
      name: _name.text.trim(),
      category: _category,
      targetAmount: _targetAmount.text.trim(),
      currentAmount: _currentAmount.text.trim().isEmpty ? '0' : _currentAmount.text.trim(),
      targetDate: _targetDate == null ? null : DateFormat('yyyy-MM-dd').format(_targetDate!),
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
            Text(isEdit ? 'Edit financial goal' : 'New financial goal',
                style: const TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w600)),
            const SizedBox(height: 16),
            TextField(
              controller: _name,
              style: const TextStyle(color: Colors.white),
              decoration: const InputDecoration(labelText: 'Name', labelStyle: TextStyle(color: _foregroundMuted)),
            ),
            const SizedBox(height: 8),
            DropdownButtonFormField<String>(
              initialValue: _category,
              dropdownColor: const Color(0xFF151E23),
              style: const TextStyle(color: Colors.white),
              decoration: const InputDecoration(labelText: 'Category', labelStyle: TextStyle(color: _foregroundMuted)),
              items: FinancialGoalModel.categories
                  .map((c) => DropdownMenuItem(value: c, child: Text(c.replaceAll('_', ' '))))
                  .toList(),
              onChanged: (v) => setState(() => _category = v),
            ),
            const SizedBox(height: 8),
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _targetAmount,
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    style: const TextStyle(color: Colors.white),
                    decoration: const InputDecoration(
                      labelText: 'Target amount',
                      labelStyle: TextStyle(color: _foregroundMuted),
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: TextField(
                    controller: _currentAmount,
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    style: const TextStyle(color: Colors.white),
                    decoration: const InputDecoration(
                      labelText: 'Current amount',
                      labelStyle: TextStyle(color: _foregroundMuted),
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            OutlinedButton(
              onPressed: _pickDate,
              child: Text(_targetDate == null
                  ? 'Target date (optional)'
                  : DateFormat('yyyy-MM-dd').format(_targetDate!)),
            ),
            const SizedBox(height: 16),
            SizedBox(
              width: double.infinity,
              child: FilledButton(
                onPressed: _save,
                style: FilledButton.styleFrom(backgroundColor: _teal, foregroundColor: const Color(0xFF0B0F14)),
                child: Text(isEdit ? 'Save changes' : 'Create goal'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
