import 'package:flutter/material.dart';

import '../features/actions/actions_repository.dart';
import '../features/actions/actions_screen.dart';
import '../features/finance/finance_repository.dart';
import '../features/finance/finance_screen.dart';
import '../features/inventory/inventory_repository.dart';
import '../features/inventory/inventory_screen.dart';
import '../features/transactions/transactions_repository.dart';
import '../features/transactions/transactions_screen.dart';
import '../features/objectives/objectives_repository.dart';
import '../features/objectives/objectives_screen.dart';
import '../features/routines/routines_repository.dart';
import '../features/routines/routines_screen.dart';
import '../features/wellbeing/wellbeing_repository.dart';
import '../features/wellbeing/wellbeing_screen.dart';

/// Bottom-nav wrapper, now covering all seven domains built so far.
/// Grows by one tab per Phase 6 domain added — no domain-specific logic
/// lives here, just navigation.
class HomeShell extends StatefulWidget {
  const HomeShell({
    super.key,
    required this.actionsRepository,
    required this.objectivesRepository,
    required this.routinesRepository,
    required this.financeRepository,
    required this.wellbeingRepository,
    required this.inventoryRepository,
    required this.transactionsRepository,
  });

  final ActionsRepository actionsRepository;
  final ObjectivesRepository objectivesRepository;
  final RoutinesRepository routinesRepository;
  final FinanceRepository financeRepository;
  final WellbeingRepository wellbeingRepository;
  final InventoryRepository inventoryRepository;
  final TransactionsRepository transactionsRepository;

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int _index = 0;

  static const _slate = Color(0xFF151E23);
  static const _teal = Color(0xFF00D4C8);
  static const _foregroundMuted = Color(0xFF828C93);

  @override
  Widget build(BuildContext context) {
    final screens = [
      ActionsScreen(repository: widget.actionsRepository),
      ObjectivesScreen(repository: widget.objectivesRepository),
      RoutinesScreen(repository: widget.routinesRepository),
      FinanceScreen(repository: widget.financeRepository),
      WellbeingScreen(repository: widget.wellbeingRepository),
      InventoryScreen(repository: widget.inventoryRepository),
      TransactionsScreen(
        repository: widget.transactionsRepository,
        financeRepository: widget.financeRepository,
      ),
    ];

    return Scaffold(
      body: IndexedStack(index: _index, children: screens),
      bottomNavigationBar: BottomNavigationBar(
        currentIndex: _index,
        onTap: (i) => setState(() => _index = i),
        backgroundColor: _slate,
        selectedItemColor: _teal,
        unselectedItemColor: _foregroundMuted,
        type: BottomNavigationBarType.fixed,
        items: const [
          BottomNavigationBarItem(icon: Icon(Icons.check_circle_outline), label: 'Actions'),
          BottomNavigationBarItem(icon: Icon(Icons.flag_outlined), label: 'Objectives'),
          BottomNavigationBarItem(icon: Icon(Icons.repeat), label: 'Routines'),
          BottomNavigationBarItem(icon: Icon(Icons.savings_outlined), label: 'Finance'),
          BottomNavigationBarItem(icon: Icon(Icons.spa_outlined), label: 'WellBeing'),
          BottomNavigationBarItem(icon: Icon(Icons.inventory_2_outlined), label: 'Inventory'),
          BottomNavigationBarItem(icon: Icon(Icons.receipt_long_outlined), label: 'Transactions'),
        ],
      ),
    );
  }
}
