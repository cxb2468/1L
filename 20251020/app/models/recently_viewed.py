from app.models import db
from datetime import datetime


class RecentlyViewed(db.Model):
    __tablename__ = 'recently_viewed'
    
    id = db.Column(db.Integer, primary_key=True)
    viewed_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # 外键
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    book_id = db.Column(db.Integer, db.ForeignKey('books.id'), nullable=False)
    
    # 关系
    book = db.relationship('Book', backref='recently_viewed_records')
    
    def __repr__(self):
        return f'<RecentlyViewed User {self.user_id} Book {self.book_id}>'