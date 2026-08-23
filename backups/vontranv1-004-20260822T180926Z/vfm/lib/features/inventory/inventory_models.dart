/// Mirrors `Inventory/api_serializers.py`'s `CategorySerializer` and
/// `ItemSerializer` field-for-field, same discipline as every other
/// domain. Two related entities in one file (not two), same call the
/// web app made for `/inventory` — Items need a Category picker that
/// only makes sense once Categories exist, so they're built and read
/// together even though each gets its own local table/CRUD methods.
///
/// `image`/`thumbnail` need multipart form-data, which this app's
/// JSON-only `ApiClient` doesn't support — same explicit scope gap the
/// web `/inventory` page already carries (and WellBeing's media fields
/// before it). Not stored locally, not sent, not displayed.
library;

/// Mirrors `CATEGORY_ICON_CHOICES` on the backend `Category` model —
/// stored as the raw value (e.g. `'box'`), rendered as a label locally
/// since Flutter doesn't have Font Awesome wired up the way the web
/// app's `fa-solid fa-{value}` templates do.
const kCategoryIconChoices = <String, String>{
  'box': 'General',
  'laptop': 'Computers',
  'mobile-screen-button': 'Phones',
  'tv': 'Electronics',
  'car': 'Vehicles',
  'house': 'Property',
  'shirt': 'Clothing',
  'couch': 'Furniture',
  'screwdriver-wrench': 'Tools',
  'file': 'Documents',
  'book': 'Books',
  'kitchen-set': 'Kitchen',
  'dumbbell': 'Sports & Fitness',
  'gem': 'Jewelry & Valuables',
  'paw': 'Pets',
  'gamepad': 'Games & Hobbies',
};

const kDefaultCategoryIcon = 'box';

/// Mirrors `Item.CONDITION_CHOICES` on the backend.
const kItemConditionChoices = <String, String>{
  'new': 'New',
  'used_like_new': 'Used - Like New',
  'used_good': 'Used - Good',
  'used_fair': 'Used - Fair',
  'damaged': 'Damaged',
};

class CategoryModel {
  CategoryModel({
    required this.clientId,
    this.serverId,
    required this.name,
    required this.icon,
    this.parentServerId,
    this.fullPath,
    required this.updatedAt,
    required this.syncVersion,
    this.deleted = false,
  });

  final String clientId;
  final int? serverId;
  final String name;
  final String icon;
  // Parent is referenced by server id, not client id — same pragmatic
  // choice as Item->Category below. A category created offline with a
  // parent that's also offline-only can't be linked until both have
  // pushed; acceptable narrow gap for this slice, same class of
  // limitation the build plan already accepts elsewhere pre-Phase-7.
  final int? parentServerId;
  final String? fullPath; // server-computed, read-only display value
  final String updatedAt;
  final int syncVersion;
  final bool deleted;

  factory CategoryModel.fromLocalRow(Map<String, Object?> row) {
    return CategoryModel(
      clientId: row['client_id'] as String,
      serverId: row['server_id'] as int?,
      name: row['name'] as String,
      icon: row['icon'] as String? ?? kDefaultCategoryIcon,
      parentServerId: row['parent'] as int?,
      fullPath: row['full_path'] as String?,
      updatedAt: row['updated_at'] as String,
      syncVersion: row['sync_version'] as int,
      deleted: (row['deleted'] as int) == 1,
    );
  }

  Map<String, Object?> toLocalRow() => {
        'client_id': clientId,
        'server_id': serverId,
        'name': name,
        'icon': icon,
        'parent': parentServerId,
        'full_path': fullPath,
        'updated_at': updatedAt,
        'sync_version': syncVersion,
        'deleted': deleted ? 1 : 0,
      };

  factory CategoryModel.fromApi(Map<String, dynamic> json, {required String clientId}) {
    return CategoryModel(
      clientId: clientId,
      serverId: json['id'] as int?,
      name: json['name'] as String? ?? '',
      icon: json['icon'] as String? ?? kDefaultCategoryIcon,
      parentServerId: json['parent'] as int?,
      fullPath: json['full_path'] as String?,
      updatedAt: DateTime.now().toIso8601String(),
      syncVersion: 0,
    );
  }

  /// Writable fields only — `full_path` is a `SerializerMethodField`,
  /// always server-computed, never sent. `image`/`thumbnail` omitted
  /// per the multipart scope gap noted above.
  Map<String, dynamic> toApiBody() => {
        'name': name,
        'icon': icon,
        'parent': parentServerId,
      };

  CategoryModel copyWith({
    String? name,
    String? icon,
    int? parentServerId,
    bool clearParent = false,
    String? fullPath,
    String? updatedAt,
    int? syncVersion,
    int? serverId,
    bool? deleted,
  }) {
    return CategoryModel(
      clientId: clientId,
      serverId: serverId ?? this.serverId,
      name: name ?? this.name,
      icon: icon ?? this.icon,
      parentServerId: clearParent ? null : (parentServerId ?? this.parentServerId),
      fullPath: fullPath ?? this.fullPath,
      updatedAt: updatedAt ?? this.updatedAt,
      syncVersion: syncVersion ?? this.syncVersion,
      deleted: deleted ?? this.deleted,
    );
  }
}

class ItemModel {
  ItemModel({
    required this.clientId,
    this.serverId,
    required this.name,
    this.categoryServerId,
    this.dateAcquired,
    this.condition,
    this.purpose,
    this.itemType,
    required this.updatedAt,
    required this.syncVersion,
    this.deleted = false,
  });

  final String clientId;
  final int? serverId;
  final String name;
  final int? categoryServerId;
  final String? dateAcquired; // yyyy-MM-dd
  final String? condition;
  final String? purpose;
  final String? itemType;
  final String updatedAt;
  final int syncVersion;
  final bool deleted;

  factory ItemModel.fromLocalRow(Map<String, Object?> row) {
    return ItemModel(
      clientId: row['client_id'] as String,
      serverId: row['server_id'] as int?,
      name: row['name'] as String,
      categoryServerId: row['category'] as int?,
      dateAcquired: row['date_acquired'] as String?,
      condition: row['condition'] as String?,
      purpose: row['purpose'] as String?,
      itemType: row['item_type'] as String?,
      updatedAt: row['updated_at'] as String,
      syncVersion: row['sync_version'] as int,
      deleted: (row['deleted'] as int) == 1,
    );
  }

  Map<String, Object?> toLocalRow() => {
        'client_id': clientId,
        'server_id': serverId,
        'name': name,
        'category': categoryServerId,
        'date_acquired': dateAcquired,
        'condition': condition,
        'purpose': purpose,
        'item_type': itemType,
        'updated_at': updatedAt,
        'sync_version': syncVersion,
        'deleted': deleted ? 1 : 0,
      };

  factory ItemModel.fromApi(Map<String, dynamic> json, {required String clientId}) {
    return ItemModel(
      clientId: clientId,
      serverId: json['id'] as int?,
      name: json['name'] as String? ?? '',
      categoryServerId: json['category'] as int?,
      dateAcquired: json['date_acquired'] as String?,
      condition: json['condition'] as String?,
      purpose: json['purpose'] as String?,
      itemType: json['item_type'] as String?,
      updatedAt: DateTime.now().toIso8601String(),
      syncVersion: 0,
    );
  }

  /// Writable fields only — `image`/`thumbnail` omitted per the
  /// multipart scope gap noted above.
  Map<String, dynamic> toApiBody() => {
        'name': name,
        'category': categoryServerId,
        'date_acquired': dateAcquired,
        'condition': condition,
        'purpose': purpose,
        'item_type': itemType,
      };

  ItemModel copyWith({
    String? name,
    int? categoryServerId,
    bool clearCategory = false,
    String? dateAcquired,
    String? condition,
    String? purpose,
    String? itemType,
    String? updatedAt,
    int? syncVersion,
    int? serverId,
    bool? deleted,
  }) {
    return ItemModel(
      clientId: clientId,
      serverId: serverId ?? this.serverId,
      name: name ?? this.name,
      categoryServerId: clearCategory ? null : (categoryServerId ?? this.categoryServerId),
      dateAcquired: dateAcquired ?? this.dateAcquired,
      condition: condition ?? this.condition,
      purpose: purpose ?? this.purpose,
      itemType: itemType ?? this.itemType,
      updatedAt: updatedAt ?? this.updatedAt,
      syncVersion: syncVersion ?? this.syncVersion,
      deleted: deleted ?? this.deleted,
    );
  }
}
