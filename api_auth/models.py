from typing import Optional
import datetime
from sqlalchemy import (
    Index, Integer, String, text, Text, Boolean,
    ForeignKeyConstraint, DateTime,
)
from settings.database import Base
from sqlalchemy.orm import Mapped, mapped_column, relationship


class LkpUserRole(Base):
    __tablename__ = 'lkp_user_role'
    __table_args__ = (
        Index('role', 'role', unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    role: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('true'))


class TblUser(Base):
    __tablename__ = 'tbl_user'
    __table_args__ = (
        ForeignKeyConstraint(['created_by_user_id'], ['tbl_user.id'], name='tbl_user_ibfk_2'),
        ForeignKeyConstraint(['deleted_by_user_id'], ['tbl_user.id'], name='tbl_user_ibfk_4'),
        ForeignKeyConstraint(['role_id'], ['lkp_user_role.id'], name='tbl_user_ibfk_1'),
        ForeignKeyConstraint(['updated_by_user_id'], ['tbl_user.id'], name='tbl_user_ibfk_3'),
        Index('created_by_user_id', 'created_by_user_id'),
        Index('deleted_by_user_id', 'deleted_by_user_id'),
        Index('email', 'email', unique=True),
        Index('role_id', 'role_id'),
        Index('updated_by_user_id', 'updated_by_user_id')
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    email: Mapped[str] = mapped_column(String(128), nullable=False)
    password: Mapped[str] = mapped_column(String(512), nullable=False)
    role_id: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, nullable=False, server_default=text('CURRENT_TIMESTAMP'))
    status: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('true'))
    phone: Mapped[Optional[str]] = mapped_column(String(16))
    reason_for_registering: Mapped[Optional[str]] = mapped_column(Text)
    original_profile_image_filename: Mapped[Optional[str]] = mapped_column(String(256))
    hashed_profile_image_filename: Mapped[Optional[str]] = mapped_column(String(256))
    recent_login: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    previous_login: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    refresh_token: Mapped[Optional[str]] = mapped_column(String(512))
    access_key: Mapped[Optional[str]] = mapped_column(String(128))
    secret_hash: Mapped[Optional[str]] = mapped_column(String(256))
    password_reset_token: Mapped[Optional[str]] = mapped_column(String(256))
    secret_hash: Mapped[Optional[str]] = mapped_column(String(256))
    reviewed_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    reviewed_by_user_id: Mapped[Optional[int]] = mapped_column(Integer)
    is_approved: Mapped[Optional[bool]] = mapped_column(Boolean)
    review_remarks: Mapped[Optional[str]] = mapped_column(Text)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(Integer)
    updated_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    updated_by_user_id: Mapped[Optional[int]] = mapped_column(Integer)
    deleted_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    deleted_by_user_id: Mapped[Optional[int]] = mapped_column(Integer)
    # Forward relationships only - no back_poupulates
    role: Mapped['LkpUserRole'] = relationship('LkpUserRole')
    created_by_user: Mapped[Optional['TblUser']] = relationship('TblUser', foreign_keys=[created_by_user_id], remote_side=[id])
    updated_by_user: Mapped[Optional['TblUser']] = relationship('TblUser', foreign_keys=[updated_by_user_id], remote_side=[id])
    deleted_by_user: Mapped[Optional['TblUser']] = relationship('TblUser', foreign_keys=[deleted_by_user_id], remote_side=[id])
