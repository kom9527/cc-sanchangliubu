from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, UniqueConstraint

class MemoTag(Base):
    __tablename__ = 'memo_tags'
    
    memo_id = Column(Integer, primary_key=True)
    tag_id = Column(Integer, nullable=False, unique=True, index=True, autoincrement=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint('tag_id', 'memo_id'),
    )

class Tag(Base):
    __tablename__ = 'tags'
    
    id = Column(Integer, primary_key=True)
    name = Column(String(20), nullable=False, unique=True, index=True, autoincrement=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint('name'),
    )

# Create the tables
Base.metadata.create_all(bind=engine)