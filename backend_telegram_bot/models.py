from sqlalchemy import Column, BigInteger, String, Boolean, DateTime, Integer, Numeric
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.declarative import declarative_base
import datetime

Base = declarative_base()

class User(Base):
    __tablename__ = 'users'
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    telegram_id = Column(BigInteger, unique=True, nullable=False)
    phone = Column(String, nullable=False)
    wb_session = Column(JSONB, nullable=True)  # cookies + localStorage
    is_authorized = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)
    subscription_until = Column(DateTime, nullable=True)  # дата окончания подписки
    autobron_count = Column(Integer, default=0, nullable=False)  # количество оплаченных автоброней

class Payment(Base):
    __tablename__ = 'payments'
    id = Column(Integer, primary_key=True, autoincrement=True)
    telegram_id = Column(BigInteger, nullable=False)
    amount = Column(Numeric, nullable=False)
    service_type = Column(String, nullable=False)  # subscription, autobook, etc
    status = Column(String, nullable=False)  # pending, paid, failed
    date = Column(DateTime, default=datetime.datetime.utcnow)
    invoice_payload = Column(String, nullable=True)
    provider_payment_charge_id = Column(String, nullable=True) 

class Warehouse(Base):
    __tablename__ = 'warehouses'
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, unique=True, nullable=False) 

class TimeslotRequest(Base):
    __tablename__ = 'timeslot_requests'
    id = Column(Integer, primary_key=True, autoincrement=True)
    telegram_id = Column(BigInteger, nullable=False)
    warehouse_id = Column(Integer, nullable=True)
    warehouse_name = Column(String, nullable=True)
    supply_type = Column(String, nullable=True)
    date_choice = Column(String, nullable=True)
    coefficient = Column(String, nullable=True)
    status = Column(String, nullable=False, default='pending')  # pending, success, failed, notified
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)
    result_info = Column(String, nullable=True)  # информация о найденном таймслоте или ошибке

class AutobookRequest(Base):
    __tablename__ = 'autobook_requests'
    id = Column(Integer, primary_key=True, autoincrement=True)
    telegram_id = Column(BigInteger, nullable=False)
    profile_name = Column(String, nullable=True)
    draft_index = Column(Integer, nullable=True)
    warehouse_id = Column(Integer, nullable=True)
    warehouse_name = Column(String, nullable=True)
    transit_warehouse = Column(String, nullable=True)
    supply_type = Column(String, nullable=True)
    date_choice = Column(String, nullable=True)
    coefficient = Column(String, nullable=True)
    protection_enabled = Column(Boolean, default=True)  # защита от бронирования день-в-день (True = включена)
    status = Column(String, nullable=False, default='pending')  # pending, success, failed, notified
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)
    result_info = Column(String, nullable=True)  # информация о забронированной поставке или ошибке 