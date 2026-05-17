from peewee import *
from datetime import datetime
import os

# Define your database
db = SqliteDatabase('items.db')

# Define the Peewee model that will be used to interact with the database
class Item(Model):
    id = AutoField()
    name = CharField()
    value = CharField()
    last_change = DateTimeField(default=datetime.now)

    class Meta:
        database = db

# Initialize your database and create tables
db.connect()
db.create_tables([Item], safe=True)

class ItemStore:
    def __init__(self, item_model):
        self.model = item_model
        self.current_item = None

    def path(self, *args, **kwargs):
        # This method might not directly map to a Peewee concept but could handle file paths for exports/imports
        pass

    def load(self, item_id, key="id"):
        try:
            self.current_item = self.model.get(self.model.id == item_id)
        except self.model.DoesNotExist:
            self.current_item = None
        return self.current_item

    def new(self, keep_old_data=False):
        if not keep_old_data or not self.current_item:
            self.current_item = self.model()
        else:
            # Optionally, implement logic to duplicate or reset fields while keeping certain information
            pass

    def save(self):
        if self.current_item:
            self.current_item.save()

    def delete(self):
        if self.current_item:
            self.current_item.delete_instance()
            self.new(keep_old_data=False)  # Reset the current item after deletion

# Usage example:
item_store = ItemStore(Item)
item_store.new()
item_store.current_item.name = "Test Item"
item_store.current_item.value = "Some Value"
item_store.save()  # Creates a new item in the database

loaded_item = item_store.load(1)  # Load the item with ID 1
if loaded_item:
    print(f"Loaded item: {loaded_item.name}, {loaded_item.value}")

loaded_item.value = "Updated Value"
item_store.save()  # Updates the item in the database

