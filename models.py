from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
#import uuid随机字符串可以通过这个实现
'''
的 id 是自增的，不是随机的。
由数据库自动管理生成，不用你手动赋值。
用户每次请求创建新数据时，会自动获得一个新的唯一 id。
primary key），默认是整型（Integer）。在大多数数据库（比如 SQLite、PostgreSQL、MySQL）中，当你声明一个整型主键时，数据库会自动帮你生成自增（auto-increment）的整数ID

这里的user_id是唯一的，可以用来作为用户的标识符，需要自己提供或程序生成，不是数据库自动生成的
一般需要在flask中增加用户填写和提交请求的路由接口

修改了数据库的操作命令以后需要进行迁移在开发阶段直接删除新建即可
'''
db = SQLAlchemy()

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(80), unique=True, nullable=False) # 用户名
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False) # 将 password 改为了 password_hash
    registration_time = db.Column(db.DateTime, default=datetime.utcnow)

    def __init__(self, user_id, email, password):
        self.user_id = user_id
        self.email = email
        self.set_password(password) # 使用 set_password 方法设置密码

    def set_password(self, password):
        self.password_hash = generate_password_hash(password) # 密码哈希

    def check_password(self, password):
        return check_password_hash(self.password_hash, password) # 密码验证

    def __repr__(self):
        return f'<User {self.user_id}>'

class Conversation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(50), nullable=False)
    thread_id = db.Column(db.String(50), nullable=False)
    role = db.Column(db.String(10), nullable=False)  # 'user' or 'assistant'
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class File(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(50), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    filepath = db.Column(db.String(255), nullable=False)
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)
