import 'package:flutter/material.dart';
import 'package:uuid/uuid.dart';

import 'inventory_models.dart';
import 'inventory_repository.dart';

/// Mirrors `/inventory` on the web app: `Category`/`Item` CRUD, two
/// tabs (Items default, Categories) rather than one flat list — Items
/// need a Category picker that only makes sense once Categories exist.
/// Categories support nesting via `parent`, rendered via the
/// server-computed `full_path`.
class InventoryScreen extends StatefulWidget {
  const InventoryScreen({super.key, required this.repository});

  final InventoryRepository repository;

  @override
  State<InventoryScreen> createState() => _InventoryScreenState();
}

class _InventoryScreenState extends State<InventoryScreen> with SingleTickerProviderStateMixin {
  late final TabController _tabController;
  List<ItemModel>? _items;
  List<CategoryModel>? _categories;
  bool _busy = false;

  static const _night = Color(0xFF0B0F14);
  static const _slate = Color(0xFF151E23);
  static const _teal = Color(0xFF00D4C8);
  static const _foregroundMuted = Color(0xFF828C93);

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 2, vsync: this);
    _load();
  }

  @override
  void dispose() {
    _tabController.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    final localItems = await widget.repository.getLocalItems();
    final localCategories = await widget.repository.getLocalCategories();
    if (mounted) {
      setState(() {
        _items = localItems;
        _categories = localCategories;
      });
    }

    await widget.repository.pullCategoriesFromServer();
    await widget.repository.pullItemsFromServer();

    final items = await widget.repository.getLocalItems();
    final categories = await widget.repository.getLocalCategories();
    if (mounted) {
      setState(() {
        _items = items;
        _categories = categories;
      });
    }
  }

  String _categoryLabel(int? serverId) {
    if (serverId == null || _categories == null) return 'Uncategorized';
    final match = _categories!.where((c) => c.serverId == serverId);
    if (match.isEmpty) return 'Uncategorized';
    return match.first.fullPath ?? match.first.name;
  }

  Future<void> _openItemForm({ItemModel? existing}) async {
    final result = await showModalBottomSheet<ItemModel>(
      context: context,
      isScrollControlled: true,
      backgroundColor: _slate,
      builder: (context) => _ItemForm(existing: existing, categories: _categories ?? const []),
    );
    if (result == null) return;

    setState(() => _busy = true);
    if (existing == null) {
      await widget.repository.createItem(result);
    } else {
      await widget.repository.updateItem(result);
    }
    final refreshed = await widget.repository.getLocalItems();
    if (mounted) {
      setState(() {
        _items = refreshed;
        _busy = false;
      });
    }
  }

  Future<void> _openCategoryForm({CategoryModel? existing}) async {
    final result = await showModalBottomSheet<CategoryModel>(
      context: context,
      isScrollControlled: true,
      backgroundColor: _slate,
      builder: (context) => _CategoryForm(existing: existing, categories: _categories ?? const []),
    );
    if (result == null) return;

    setState(() => _busy = true);
    if (existing == null) {
      await widget.repository.createCategory(result);
    } else {
      await widget.repository.updateCategory(result);
    }
    final refreshed = await widget.repository.getLocalCategories();
    if (mounted) {
      setState(() {
        _categories = refreshed;
        _busy = false;
      });
    }
  }

  Future<void> _confirmDeleteItem(ItemModel item) async {
    if (!await _confirmDialog('Delete item?', '"${item.name}" will be removed.')) return;
    setState(() => _busy = true);
    await widget.repository.deleteItem(item);
    final refreshed = await widget.repository.getLocalItems();
    if (mounted) {
      setState(() {
        _items = refreshed;
        _busy = false;
      });
    }
  }

  Future<void> _confirmDeleteCategory(CategoryModel category) async {
    if (!await _confirmDialog(
      'Delete category?',
      '"${category.name}" and its link to any items will be removed.',
    )) {
      return;
    }
    setState(() => _busy = true);
    await widget.repository.deleteCategory(category);
    final refreshed = await widget.repository.getLocalCategories();
    if (mounted) {
      setState(() {
        _categories = refreshed;
        _busy = false;
      });
    }
  }

  Future<bool> _confirmDialog(String title, String body) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: _slate,
        title: Text(title, style: const TextStyle(color: Colors.white)),
        content: Text(body, style: const TextStyle(color: _foregroundMuted)),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
          TextButton(onPressed: () => Navigator.pop(context, true), child: const Text('Delete')),
        ],
      ),
    );
    return confirmed == true;
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: _night,
      appBar: AppBar(
        backgroundColor: _night,
        elevation: 0,
        title: const Text('Inventory', style: TextStyle(color: Colors.white)),
        bottom: TabBar(
          controller: _tabController,
          indicatorColor: _teal,
          labelColor: _teal,
          unselectedLabelColor: _foregroundMuted,
          tabs: const [Tab(text: 'Items'), Tab(text: 'Categories')],
        ),
      ),
      floatingActionButton: FloatingActionButton(
        backgroundColor: _teal,
        onPressed: _busy
            ? null
            : () => _tabController.index == 0 ? _openItemForm() : _openCategoryForm(),
        child: const Icon(Icons.add, color: _night),
      ),
      body: Stack(
        children: [
          TabBarView(
            controller: _tabController,
            children: [_buildItemsTab(), _buildCategoriesTab()],
          ),
          if (_busy) const Positioned(top: 0, left: 0, right: 0, child: LinearProgressIndicator(color: _teal, minHeight: 2)),
        ],
      ),
    );
  }

  Widget _buildItemsTab() {
    if (_items == null) {
      return const Center(child: CircularProgressIndicator(color: _teal));
    }
    if (_items!.isEmpty) {
      return RefreshIndicator(
        color: _teal,
        onRefresh: _load,
        child: ListView(
          children: const [
            SizedBox(height: 120),
            Center(child: Text('No items yet. Tap + to add one.', style: TextStyle(color: _foregroundMuted))),
          ],
        ),
      );
    }
    return RefreshIndicator(
      color: _teal,
      onRefresh: _load,
      child: ListView.separated(
        padding: const EdgeInsets.all(16),
        itemCount: _items!.length,
        separatorBuilder: (_, __) => const SizedBox(height: 8),
        itemBuilder: (context, i) {
          final item = _items![i];
          return Dismissible(
            key: ValueKey(item.clientId),
            direction: DismissDirection.endToStart,
            background: Container(
              alignment: Alignment.centerRight,
              padding: const EdgeInsets.only(right: 20),
              color: Colors.red.withValues(alpha: 0.15),
              child: const Icon(Icons.delete, color: Colors.redAccent),
            ),
            confirmDismiss: (_) async {
              await _confirmDeleteItem(item);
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
                onTap: () => _openItemForm(existing: item),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(item.name, style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w600)),
                    const SizedBox(height: 6),
                    Text(_categoryLabel(item.categoryServerId), style: const TextStyle(color: _teal, fontSize: 12)),
                    if (item.condition != null) ...[
                      const SizedBox(height: 4),
                      Text(kItemConditionChoices[item.condition] ?? item.condition!,
                          style: const TextStyle(color: _foregroundMuted, fontSize: 11)),
                    ],
                    if (item.dateAcquired != null && item.dateAcquired!.isNotEmpty) ...[
                      const SizedBox(height: 4),
                      Text('Acquired: ${item.dateAcquired}', style: const TextStyle(color: _foregroundMuted, fontSize: 11)),
                    ],
                  ],
                ),
              ),
            ),
          );
        },
      ),
    );
  }

  Widget _buildCategoriesTab() {
    if (_categories == null) {
      return const Center(child: CircularProgressIndicator(color: _teal));
    }
    if (_categories!.isEmpty) {
      return RefreshIndicator(
        color: _teal,
        onRefresh: _load,
        child: ListView(
          children: const [
            SizedBox(height: 120),
            Center(child: Text('No categories yet. Tap + to add one.', style: TextStyle(color: _foregroundMuted))),
          ],
        ),
      );
    }
    return RefreshIndicator(
      color: _teal,
      onRefresh: _load,
      child: ListView.separated(
        padding: const EdgeInsets.all(16),
        itemCount: _categories!.length,
        separatorBuilder: (_, __) => const SizedBox(height: 8),
        itemBuilder: (context, i) {
          final category = _categories![i];
          return Dismissible(
            key: ValueKey(category.clientId),
            direction: DismissDirection.endToStart,
            background: Container(
              alignment: Alignment.centerRight,
              padding: const EdgeInsets.only(right: 20),
              color: Colors.red.withValues(alpha: 0.15),
              child: const Icon(Icons.delete, color: Colors.redAccent),
            ),
            confirmDismiss: (_) async {
              await _confirmDeleteCategory(category);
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
                onTap: () => _openCategoryForm(existing: category),
                child: Row(
                  children: [
                    Container(
                      width: 32,
                      height: 32,
                      alignment: Alignment.center,
                      decoration: BoxDecoration(
                        color: Colors.white.withValues(alpha: 0.06),
                        borderRadius: BorderRadius.circular(6),
                      ),
                      child: const Icon(Icons.inventory_2_outlined, color: _teal, size: 16),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Text(
                        category.fullPath ?? category.name,
                        style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w600),
                      ),
                    ),
                    Text(kCategoryIconChoices[category.icon] ?? category.icon,
                        style: const TextStyle(color: _foregroundMuted, fontSize: 11)),
                  ],
                ),
              ),
            ),
          );
        },
      ),
    );
  }
}

class _ItemForm extends StatefulWidget {
  const _ItemForm({this.existing, required this.categories});

  final ItemModel? existing;
  final List<CategoryModel> categories;

  @override
  State<_ItemForm> createState() => _ItemFormState();
}

class _ItemFormState extends State<_ItemForm> {
  late final TextEditingController _name;
  late final TextEditingController _purpose;
  late final TextEditingController _itemType;
  int? _categoryServerId;
  String? _condition;
  DateTime? _dateAcquired;

  static const _teal = Color(0xFF00D4C8);
  static const _foregroundMuted = Color(0xFF828C93);

  @override
  void initState() {
    super.initState();
    final e = widget.existing;
    _name = TextEditingController(text: e?.name ?? '');
    _purpose = TextEditingController(text: e?.purpose ?? '');
    _itemType = TextEditingController(text: e?.itemType ?? '');
    _categoryServerId = e?.categoryServerId;
    _condition = e?.condition;
    _dateAcquired = e?.dateAcquired != null && e!.dateAcquired!.isNotEmpty ? DateTime.tryParse(e.dateAcquired!) : null;
  }

  Future<void> _pickDate() async {
    final picked = await showDatePicker(
      context: context,
      initialDate: _dateAcquired ?? DateTime.now(),
      firstDate: DateTime(1990),
      lastDate: DateTime(2100),
    );
    if (picked != null) setState(() => _dateAcquired = picked);
  }

  void _save() {
    if (_name.text.trim().isEmpty) return;
    final now = DateTime.now().toIso8601String();
    final d = _dateAcquired;
    final model = ItemModel(
      clientId: widget.existing?.clientId ?? const Uuid().v4(),
      serverId: widget.existing?.serverId,
      name: _name.text.trim(),
      categoryServerId: _categoryServerId,
      dateAcquired: d == null
          ? null
          : '${d.year.toString().padLeft(4, '0')}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}',
      condition: _condition,
      purpose: _purpose.text.trim().isEmpty ? null : _purpose.text.trim(),
      itemType: _itemType.text.trim().isEmpty ? null : _itemType.text.trim(),
      updatedAt: now,
      syncVersion: widget.existing?.syncVersion ?? 0,
    );
    Navigator.pop(context, model);
  }

  @override
  Widget build(BuildContext context) {
    final isEdit = widget.existing != null;
    return Padding(
      padding: EdgeInsets.only(left: 16, right: 16, top: 16, bottom: MediaQuery.of(context).viewInsets.bottom + 16),
      child: SingleChildScrollView(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(isEdit ? 'Edit item' : 'New item',
                style: const TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w600)),
            const SizedBox(height: 16),
            TextField(
              controller: _name,
              style: const TextStyle(color: Colors.white),
              decoration: const InputDecoration(labelText: 'Name', labelStyle: TextStyle(color: _foregroundMuted)),
            ),
            const SizedBox(height: 8),
            DropdownButtonFormField<int?>(
              initialValue: _categoryServerId,
              dropdownColor: const Color(0xFF151E23),
              style: const TextStyle(color: Colors.white),
              decoration: const InputDecoration(labelText: 'Category', labelStyle: TextStyle(color: _foregroundMuted)),
              items: [
                const DropdownMenuItem<int?>(value: null, child: Text('Uncategorized')),
                ...widget.categories.where((c) => c.serverId != null).map(
                      (c) => DropdownMenuItem<int?>(value: c.serverId, child: Text(c.fullPath ?? c.name)),
                    ),
              ],
              onChanged: (v) => setState(() => _categoryServerId = v),
            ),
            const SizedBox(height: 8),
            DropdownButtonFormField<String?>(
              initialValue: _condition,
              dropdownColor: const Color(0xFF151E23),
              style: const TextStyle(color: Colors.white),
              decoration: const InputDecoration(labelText: 'Condition', labelStyle: TextStyle(color: _foregroundMuted)),
              items: [
                const DropdownMenuItem<String?>(value: null, child: Text('Not set')),
                ...kItemConditionChoices.entries.map((e) => DropdownMenuItem(value: e.key, child: Text(e.value))),
              ],
              onChanged: (v) => setState(() => _condition = v),
            ),
            const SizedBox(height: 8),
            TextField(
              controller: _purpose,
              style: const TextStyle(color: Colors.white),
              decoration: const InputDecoration(labelText: 'Purpose (optional)', labelStyle: TextStyle(color: _foregroundMuted)),
            ),
            const SizedBox(height: 8),
            TextField(
              controller: _itemType,
              style: const TextStyle(color: Colors.white),
              decoration: const InputDecoration(labelText: 'Item type (optional)', labelStyle: TextStyle(color: _foregroundMuted)),
            ),
            const SizedBox(height: 8),
            OutlinedButton(
              onPressed: _pickDate,
              child: Text(_dateAcquired == null
                  ? 'Date acquired (optional)'
                  : '${_dateAcquired!.year.toString().padLeft(4, '0')}-${_dateAcquired!.month.toString().padLeft(2, '0')}-${_dateAcquired!.day.toString().padLeft(2, '0')}'),
            ),
            const SizedBox(height: 16),
            SizedBox(
              width: double.infinity,
              child: FilledButton(
                onPressed: _save,
                style: FilledButton.styleFrom(backgroundColor: _teal, foregroundColor: const Color(0xFF0B0F14)),
                child: Text(isEdit ? 'Save changes' : 'Create item'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _CategoryForm extends StatefulWidget {
  const _CategoryForm({this.existing, required this.categories});

  final CategoryModel? existing;
  final List<CategoryModel> categories;

  @override
  State<_CategoryForm> createState() => _CategoryFormState();
}

class _CategoryFormState extends State<_CategoryForm> {
  late final TextEditingController _name;
  late String _icon;
  int? _parentServerId;

  static const _teal = Color(0xFF00D4C8);
  static const _foregroundMuted = Color(0xFF828C93);

  @override
  void initState() {
    super.initState();
    final e = widget.existing;
    _name = TextEditingController(text: e?.name ?? '');
    _icon = e?.icon ?? kDefaultCategoryIcon;
    _parentServerId = e?.parentServerId;
  }

  void _save() {
    if (_name.text.trim().isEmpty) return;
    final now = DateTime.now().toIso8601String();
    final model = CategoryModel(
      clientId: widget.existing?.clientId ?? const Uuid().v4(),
      serverId: widget.existing?.serverId,
      name: _name.text.trim(),
      icon: _icon,
      parentServerId: _parentServerId,
      updatedAt: now,
      syncVersion: widget.existing?.syncVersion ?? 0,
    );
    Navigator.pop(context, model);
  }

  @override
  Widget build(BuildContext context) {
    final isEdit = widget.existing != null;
    // A category can't be its own parent — filter self out of the
    // picker when editing (mirrors an implicit invariant the backend
    // doesn't enforce explicitly, but the web app's picker respects).
    final parentOptions = widget.categories.where((c) => c.serverId != null && c.clientId != widget.existing?.clientId);
    return Padding(
      padding: EdgeInsets.only(left: 16, right: 16, top: 16, bottom: MediaQuery.of(context).viewInsets.bottom + 16),
      child: SingleChildScrollView(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(isEdit ? 'Edit category' : 'New category',
                style: const TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w600)),
            const SizedBox(height: 16),
            TextField(
              controller: _name,
              style: const TextStyle(color: Colors.white),
              decoration: const InputDecoration(labelText: 'Name', labelStyle: TextStyle(color: _foregroundMuted)),
            ),
            const SizedBox(height: 8),
            DropdownButtonFormField<String>(
              initialValue: _icon,
              dropdownColor: const Color(0xFF151E23),
              style: const TextStyle(color: Colors.white),
              decoration: const InputDecoration(labelText: 'Icon', labelStyle: TextStyle(color: _foregroundMuted)),
              items: kCategoryIconChoices.entries
                  .map((e) => DropdownMenuItem(value: e.key, child: Text(e.value)))
                  .toList(),
              onChanged: (v) => setState(() => _icon = v ?? kDefaultCategoryIcon),
            ),
            const SizedBox(height: 8),
            DropdownButtonFormField<int?>(
              initialValue: _parentServerId,
              dropdownColor: const Color(0xFF151E23),
              style: const TextStyle(color: Colors.white),
              decoration: const InputDecoration(labelText: 'Parent (optional)', labelStyle: TextStyle(color: _foregroundMuted)),
              items: [
                const DropdownMenuItem<int?>(value: null, child: Text('None — top level')),
                ...parentOptions.map(
                  (c) => DropdownMenuItem<int?>(value: c.serverId, child: Text(c.fullPath ?? c.name)),
                ),
              ],
              onChanged: (v) => setState(() => _parentServerId = v),
            ),
            const SizedBox(height: 16),
            SizedBox(
              width: double.infinity,
              child: FilledButton(
                onPressed: _save,
                style: FilledButton.styleFrom(backgroundColor: _teal, foregroundColor: const Color(0xFF0B0F14)),
                child: Text(isEdit ? 'Save changes' : 'Create category'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
