# OLD! see itemstore.py

from peewee import *
import json

db = SqliteDatabase('items_dynamic.db')

class DynamicItem(Model):
    id = AutoField()
    dynamic_data = TextField(default='{}')  # Store dynamic fields here as JSON

    class Meta:
        database = db

    def __getattr__(self, item):
        try:
            return super().__getattribute__(item)
        except AttributeError as e:
            data = json.loads(self.dynamic_data)
            if item in data:
                return data[item]
            else:
                # raise AttributeError(f"'{type(self).__name__}' object has no attribute '{item}'") from e
                raise

    def __setattr__(self, key, value):
        if key in ('id', 'dynamic_data') or key in self._meta.fields:
            super().__setattr__(key, value)
        else:
            data = json.loads(self.dynamic_data)
            data[key] = value
            self.dynamic_data = json.dumps(data)

db.connect()
db.create_tables([DynamicItem], safe=True)

from peewee import Model, AutoField, TextField, SqliteDatabase
from threading import Lock
import json


# This function initializes a new database connection
def initialize_db(path):
    return SqliteDatabase(path)

class BaseModel(Model):
    class Meta:
        database = None  # Placeholder, will be dynamically set

class DynamicItem(BaseModel):
    id = AutoField()
    dynamic_data = TextField(default='{}')  # Stores dynamic fields as JSON

    def __getattr__(self, item):
        try:
            return super().__getattribute__(item)
        except AttributeError:
            data = json.loads(self.dynamic_data)
            if item in data:
                return data[item]
            else:
                raise AttributeError(f"'{type(self).__name__}' object has no attribute '{item}'")

    def __setattr__(self, key, value):
        if key in ('id', 'dynamic_data') or key in self._meta.fields:
            super().__setattr__(key, value)
        else:
            data = json.loads(self.dynamic_data)
            data[key] = value
            self.dynamic_data = json.dumps(data)


class ItemStore:
    def __init__(self):
        self.lock = Lock()
        self.db = None
        self._item = DynamicItem()

    def __getattr__(self, name):
        try:
            return getattr(self._item, name)
        except AttributeError as e:
            raise AttributeError(f"{type(self).__name__} has no attribute '{name}'") from e

    def __setattr__(self, name, value):
        if name == '_item':
            super().__setattr__(name, value)
        else:
            setattr(self._item, name, value)

    def _initialize_new_item(self, dynamic_data=None):
        """Initializes a new DynamicItem instance, optionally with given dynamic data."""
        self._item = DynamicItem(dynamic_data=json.dumps(dynamic_data or {}))

    def path(self, db_path):
        self.db = initialize_db(db_path)
        BaseModel._meta.database = self.db  # Dynamically assign the database to the BaseModel
        self.db.connect()
        self.db.create_tables([DynamicItem], safe=True)
        self._initialize_new_item()

    def new(self, keep_old_data=False):
        """Resets the current item to a new, unsaved instance, optionally keeping the old dynamic data."""
        old_dynamic_data = json.loads(self._item.dynamic_data) if keep_old_data else {}
        self._initialize_new_item(dynamic_data=old_dynamic_data)

    def save(self):
        with self.lock:
            self._item.save()

    def load(self, item_id):
        try:
            self._item = DynamicItem.get(DynamicItem.id == item_id)
        except DynamicItem.DoesNotExist:
            self._item = DynamicItem()  # Reset to a new item if not found

    def delete(self):
        if self._item.id:
            self._item.delete_instance()
            self._item = DynamicItem()  # Reset to a new item after deletion

    def reload(self):
        """Reloads the current item from the database, undoing unsaved changes."""
        if self._item.id:
            self.load(self._item.id)
        else:
            self.new()  # If the current item is new/unsaved, just reset it

# Example usage:
item_store = ItemStore()
item_store.color = 'blue'  # Set a dynamic attribute
item_store.save()  # Save the item with dynamic attributes

item_store.load(item_store._item.id)  # Load the saved item
print(item_store.color)  # Access the dynamic attribute directly

item_store.delete()  # Delete the loaded item

