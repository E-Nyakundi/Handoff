import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import 'action_model.dart';
import 'actions_repository.dart';

/// Mirrors `/actions` on the web app: today's Actions, grouped by date,
/// with a complete/incomplete toggle. No create/edit/delete here, same
/// scope boundary as the web page — Actions can't be created from either
/// client yet, since `DailyGoal` creation requires an existing `day_goal`
/// id from the Yearly→Monthly→Weekly→Day tree, which is Objectives'
/// concern, not this screen's.
class ActionsScreen extends StatefulWidget {
  const ActionsScreen({super.key, required this.repository});

  final ActionsRepository repository;

  @override
  State<ActionsScreen> createState() => _ActionsScreenState();
}

class _ActionsScreenState extends State<ActionsScreen> {
  List<ActionModel>? _actions;
  String? _error;

  // Vontran canonical UI palette (build plan §1) — flat tokens only,
  // never the logo's gradient, per the locked palette-vs-gradient rule.
  static const _night = Color(0xFF0B0F14);
  static const _slate = Color(0xFF151E23);
  static const _teal = Color(0xFF00D4C8);
  static const _mint = Color(0xFF7CFFD6);
  static const _foregroundMuted = Color(0xFF828C93); // retuned for AA, per Phase 2 notes

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final today = DateFormat('yyyy-MM-dd').format(DateTime.now());
    // Local-first read happens regardless of whether the pull below
    // succeeds — this ordering (read local, then best-effort refresh)
    // is what keeps the screen usable offline.
    final local = await widget.repository.getLocalActions(date: today);
    if (mounted) setState(() => _actions = local);

    await widget.repository.pullFromServer();

    final refreshed = await widget.repository.getLocalActions(date: today);
    if (mounted) setState(() => _actions = refreshed);
  }

  Future<void> _toggle(ActionModel action) async {
    await widget.repository.setCompleted(action, !action.completed);
    final today = DateFormat('yyyy-MM-dd').format(DateTime.now());
    final refreshed = await widget.repository.getLocalActions(date: today);
    if (mounted) setState(() => _actions = refreshed);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: _night,
      appBar: AppBar(
        backgroundColor: _night,
        elevation: 0,
        title: const Text('Actions', style: TextStyle(color: Colors.white)),
      ),
      body: _buildBody(),
    );
  }

  Widget _buildBody() {
    if (_error != null) {
      return Center(child: Text(_error!, style: const TextStyle(color: _mint)));
    }
    if (_actions == null) {
      return const Center(child: CircularProgressIndicator(color: _teal));
    }
    if (_actions!.isEmpty) {
      return const Center(
        child: Text('No actions for today.', style: TextStyle(color: _foregroundMuted)),
      );
    }
    return ListView.separated(
      padding: const EdgeInsets.all(16),
      itemCount: _actions!.length,
      separatorBuilder: (_, __) => const SizedBox(height: 8),
      itemBuilder: (context, i) {
        final action = _actions![i];
        return Container(
          decoration: BoxDecoration(
            color: _slate,
            borderRadius: BorderRadius.circular(8),
            border: Border.all(color: Colors.white.withValues(alpha: 0.08)),
          ),
          child: ListTile(
            // See routines_screen.dart's identical fix for why this is set
            // explicitly — silences a cosmetic debug-only warning, nothing
            // was actually invisible on-device.
            tileColor: Colors.transparent,
            title: Text(
              action.description,
              style: TextStyle(
                color: Colors.white,
                decoration: action.completed ? TextDecoration.lineThrough : null,
              ),
            ),
            subtitle: action.startTime != null
                ? Text(action.startTime!, style: const TextStyle(color: _foregroundMuted, fontSize: 12))
                : null,
            trailing: Checkbox(
              value: action.completed,
              activeColor: _teal,
              onChanged: (_) => _toggle(action),
            ),
          ),
        );
      },
    );
  }
}
