import 'package:flutter/material.dart';

import '../finance/finance_repository.dart';
import '../finance/financial_goal_model.dart';
import 'transaction_model.dart';
import 'transactions_repository.dart';

/// Mirrors `/transactions` on the web app: read-only M-Pesa ledger,
/// status filter (client-side, no server-side filter exists), real
/// "Load more" pagination via DRF's `next` rather than the flat
/// page_size=100 fetch every other domain uses — see
/// `TransactionModel`'s docstring for why this domain is different.
///
/// `financialGoalRepository` is `FinanceRepository`, reused only for its
/// already-synced local goal cache (`getLocalGoals()`) to resolve a
/// transaction's `financial_goal` id to a name — same lookup-map pattern
/// the web page does with a fresh network call, done here from the
/// local cache instead since Finance already maintains one.
class TransactionsScreen extends StatefulWidget {
  const TransactionsScreen({
    super.key,
    required this.repository,
    required this.financeRepository,
  });

  final TransactionsRepository repository;
  final FinanceRepository financeRepository;

  @override
  State<TransactionsScreen> createState() => _TransactionsScreenState();
}

class _TransactionsScreenState extends State<TransactionsScreen> {
  List<TransactionModel>? _transactions;
  String? _nextPage;
  bool _loadingMore = false;
  bool _busy = false;
  String? _error;
  String _statusFilter = ''; // '' = All, else 'PENDING' | 'SUCCESS' | 'FAILED'
  Map<int, FinancialGoalModel> _goalById = {};

  static const _night = Color(0xFF0B0F14);
  static const _slate = Color(0xFF151E23);
  static const _teal = Color(0xFF00D4C8);
  static const _foregroundMuted = Color(0xFF828C93);
  static const _failed = Color(0xFFE05D6F);

  static const _statusFilters = [
    ('', 'All'),
    ('SUCCESS', 'Success'),
    ('PENDING', 'Pending'),
    ('FAILED', 'Failed'),
  ];

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _busy = true;
      _error = null;
    });

    // Best-effort — goal names are a nice-to-have label, not required
    // for the ledger itself, same reasoning the web page's docstring
    // gives for not blocking the page on this.
    try {
      final goals = await widget.financeRepository.getLocalGoals();
      _goalById = {for (final g in goals) if (g.serverId != null) g.serverId!: g};
    } catch (_) {
      _goalById = {};
    }

    try {
      final result = await widget.repository.firstPage();
      if (mounted) {
        setState(() {
          _transactions = result.results;
          _nextPage = result.next;
          _busy = false;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _error = 'Could not reach the API.';
          _busy = false;
        });
      }
    }
  }

  Future<void> _loadMore() async {
    final next = _nextPage;
    if (next == null || _loadingMore) return;
    setState(() => _loadingMore = true);
    try {
      final result = await widget.repository.page(next);
      if (mounted) {
        setState(() {
          _transactions = [...(_transactions ?? []), ...result.results];
          _nextPage = result.next;
          _loadingMore = false;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _error = 'Could not load more transactions.';
          _loadingMore = false;
        });
      }
    }
  }

  Color _statusColor(String status) {
    switch (status) {
      case 'SUCCESS':
        return _teal;
      case 'FAILED':
        return _failed;
      default:
        return _foregroundMuted;
    }
  }

  List<TransactionModel> get _visible {
    final all = _transactions ?? const [];
    if (_statusFilter.isEmpty) return all;
    return all.where((t) => t.status == _statusFilter).toList();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: _night,
      appBar: AppBar(
        backgroundColor: _night,
        elevation: 0,
        title: const Text('Transactions', style: TextStyle(color: Colors.white)),
      ),
      body: RefreshIndicator(
        color: _teal,
        onRefresh: _load,
        child: Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
              child: Row(
                children: [
                  for (final (value, label) in _statusFilters) ...[
                    _filterChip(value, label),
                    const SizedBox(width: 8),
                  ],
                ],
              ),
            ),
            if (_busy) const Padding(
              padding: EdgeInsets.only(top: 60),
              child: Center(child: CircularProgressIndicator(color: _teal)),
            ),
            if (!_busy && _error != null)
              Expanded(
                child: Center(
                  child: Text(_error!, style: const TextStyle(color: _foregroundMuted)),
                ),
              ),
            if (!_busy && _error == null) Expanded(child: _buildList()),
          ],
        ),
      ),
    );
  }

  Widget _filterChip(String value, String label) {
    final active = _statusFilter == value;
    return InkWell(
      onTap: () => setState(() => _statusFilter = value),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
        decoration: BoxDecoration(
          color: active ? _teal : Colors.white.withValues(alpha: 0.06),
          borderRadius: BorderRadius.circular(16),
        ),
        child: Text(label,
            style: TextStyle(color: active ? _night : Colors.white70, fontSize: 12, fontWeight: FontWeight.w600)),
      ),
    );
  }

  Widget _buildList() {
    final visible = _visible;
    if (visible.isEmpty) {
      return ListView(
        children: [
          const SizedBox(height: 100),
          Center(
            child: Text(
              _statusFilter.isEmpty ? 'No transactions yet.' : 'No ${TransactionModel.statusLabels[_statusFilter]!.toLowerCase()} transactions.',
              style: const TextStyle(color: _foregroundMuted),
            ),
          ),
        ],
      );
    }
    return ListView.separated(
      padding: const EdgeInsets.all(16),
      itemCount: visible.length + (_nextPage != null ? 1 : 0),
      separatorBuilder: (_, __) => const SizedBox(height: 8),
      itemBuilder: (context, i) {
        if (i == visible.length) {
          return Center(
            child: TextButton(
              onPressed: _loadingMore ? null : _loadMore,
              child: Text(_loadingMore ? 'Loading…' : 'Load more', style: const TextStyle(color: _teal)),
            ),
          );
        }
        final t = visible[i];
        final goalName = t.financialGoalServerId != null ? _goalById[t.financialGoalServerId]?.name : null;
        final subtitleParts = [
          t.phoneNumber,
          if (t.mpesaReceiptNumber != null) t.mpesaReceiptNumber!,
          if (goalName != null) goalName,
          if (t.createdAt.isNotEmpty) t.createdAt,
        ];
        return Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            color: _slate,
            borderRadius: BorderRadius.circular(8),
            border: Border.all(color: Colors.white.withValues(alpha: 0.08)),
          ),
          child: Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(t.formattedAmount,
                        style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w600, fontFamily: 'monospace')),
                    const SizedBox(height: 4),
                    Text(
                      subtitleParts.join(' · '),
                      style: const TextStyle(color: _foregroundMuted, fontSize: 11),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                decoration: BoxDecoration(
                  border: Border.all(color: _statusColor(t.status)),
                  borderRadius: BorderRadius.circular(4),
                ),
                child: Text(
                  TransactionModel.statusLabels[t.status] ?? t.status,
                  style: TextStyle(color: _statusColor(t.status), fontSize: 11, fontWeight: FontWeight.w600),
                ),
              ),
            ],
          ),
        );
      },
    );
  }
}
