from sqlalchemy import Column, Integer, String, ForeignKey
from sqlalchemy.orm import relationship

class Tag:
    def __init__(self, name):
        self.name = name

class MemoTag:
    def __init__(self, tag_id, memo_tag_id):
        self.tag_id = tag_id
        self.memo_tag_id = memo_tag_id

class SQLAlchemyModel:
    def __init__(self, model_name, table_name, **kwargs):
        self.model_name = model_name
        self.table_name = table_name
        self._metadata = None
        self.metadata = MetaData()
        for key, value in kwargs.items():
            if key == 'table':
                self.table_name = value
            elif key == 'model':
                self.model_name = value
            else:
                setattr(self.metadata, key, value)

    def get_all(self):
        return self.session.query(self.model_name).all()

    def get_by_id(self, id):
        return self.session.query(self.model_name).filter(self.model_name.id == id).first()

    def create(self, **kwargs):
        metadata = MetaData()
        table = Table(self.table_name, metadata, autoload_with=self.session)
        for key, value in kwargs.items():
            setattr(table.columns[key], key, value)