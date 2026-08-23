import 'package:flutter/material.dart';

import 'objective_model.dart';
import 'objectives_repository.dart';

/// Read-only browse list, mirroring the scope boundary already stated in
/// `objective_model.dart`: no create/edit here, since the backend
/// doesn't expose a mutation-friendly shape for the full tree yet.
class ObjectivesScreen extends StatefulWidget {
  const ObjectivesScreen({super.key, required this.repository});

  final ObjectivesRepository repository;

  @override
  State<ObjectivesScreen> createState() => _ObjectivesScreenState();
}

class _ObjectivesScreenState extends State<ObjectivesScreen> {
  List<ObjectiveModel>? _objectives;

  static const _night = Color(0xFF0B0F14);
  static const _slate = Color(0xFF151E23);
  static const _teal = Color(0xFF00D4C8);
  static const _violet = Color(0xFF9B8CFF);
  static const _foregroundMuted = Color(0xFF828C93);

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final local = await widget.repository.getLocalObjectives();
    if (mounted) setState(() => _objectives = local);

    await widget.repository.pullFromServer();

    final refreshed = await widget.repository.getLocalObjectives();
    if (mounted) setState(() => _objectives = refreshed);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: _night,
      appBar: AppBar(
        backgroundColor: _night,
        elevation: 0,
        title: const Text('Objectives', style: TextStyle(color: Colors.white)),
      ),
      body: RefreshIndicator(
        color: _teal,
        onRefresh: _load,
        child: _buildBody(),
      ),
    );
  }

  Widget _buildBody() {
    if (_objectives == null) {
      return const Center(child: CircularProgressIndicator(color: _teal));
    }
    if (_objectives!.isEmpty) {
      return ListView(
        children: const [
          SizedBox(height: 120),
          Center(
            child: Text(
              'No objectives yet.\nCreate one from the web app for now.',
              textAlign: TextAlign.center,
              style: TextStyle(color: _foregroundMuted),
            ),
          ),
        ],
      );
    }
    return ListView.separated(
      padding: const EdgeInsets.all(16),
      itemCount: _objectives!.length,
      separatorBuilder: (_, __) => const SizedBox(height: 8),
      itemBuilder: (context, i) {
        final o = _objectives![i];
        final pct = (o.progressPercentage ?? 0).clamp(0, 100).toDouble();
        return Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            color: _slate,
            borderRadius: BorderRadius.circular(8),
            border: Border.all(color: Colors.white.withValues(alpha: 0.08)),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(o.name, style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w600)),
              if (o.description != null && o.description!.isNotEmpty) ...[
                const SizedBox(height: 4),
                Text(o.description!, style: const TextStyle(color: _foregroundMuted, fontSize: 12)),
              ],
              const SizedBox(height: 10),
              // Flat progress bar, no gradient — per the visual-exclusions
              // rule the web app's ProgressBar already follows.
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
                  Text('${pct.toStringAsFixed(0)}%',
                      style: const TextStyle(color: _foregroundMuted, fontSize: 11)),
                  if (o.currentStreak != null && o.currentStreak! > 0)
                    Text('${o.currentStreak} day streak',
                        style: const TextStyle(color: _violet, fontSize: 11)),
                ],
              ),
            ],
          ),
        );
      },
    );
  }
}
