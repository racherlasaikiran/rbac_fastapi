from typing import Optional
import datetime
from sqlalchemy import (
    Index, Integer, String, text, Text, Boolean, Time,
    PrimaryKeyConstraint, UniqueConstraint, CheckConstraint,
    ForeignKeyConstraint, DateTime, Date, SmallInteger, Double
)
from settings.database import Base
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import ARRAY
from api_auth.models import TblUser


class LkpDatasetIndex(Base):
    __tablename__ = 'lkp_dataset_index'
    __table_args__ = (
        PrimaryKeyConstraint('id', name='lkp_dataset_index_pkey'),
        UniqueConstraint('dataset', name='lkp_dataset_index_dataset_key'),
        UniqueConstraint('dataset_code', name='lkp_dataset_index_dataset_code_key')
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_code: Mapped[str] = mapped_column(String(64), nullable=False)
    dataset: Mapped[str] = mapped_column(String(128), nullable=False)
    allowed_user_ids: Mapped[Optional[list[int]]] = mapped_column(ARRAY(Integer()))
    status: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('true'))


class TblDatasetPermission(Base):
    __tablename__ = 'tbl_dataset_permission'
    __table_args__ = (
        ForeignKeyConstraint(['created_by_user_id'], ['tbl_user.id'], ondelete='SET NULL', name='fk_created_by'),
        ForeignKeyConstraint(['deleted_by_user_id'], ['tbl_user.id'], ondelete='SET NULL', name='fk_deleted_by'),
        ForeignKeyConstraint(['updated_by_user_id'], ['tbl_user.id'], ondelete='SET NULL', name='fk_updated_by'),
        PrimaryKeyConstraint('id', name='tbl_dataset_permission_pkey')
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    dataset_id: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, nullable=False, server_default=text('CURRENT_TIMESTAMP'))
    status: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('true'))
    px_create: Mapped[Optional[bool]] = mapped_column(Boolean)
    px_read: Mapped[Optional[bool]] = mapped_column(Boolean)
    px_update: Mapped[Optional[bool]] = mapped_column(Boolean)
    px_delete: Mapped[Optional[bool]] = mapped_column(Boolean)
    px_remarks: Mapped[Optional[str]] = mapped_column(Text)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(Integer)
    updated_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    updated_by_user_id: Mapped[Optional[int]] = mapped_column(Integer)
    deleted_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    deleted_by_user_id: Mapped[Optional[int]] = mapped_column(Integer)
    # Forward relationships only - no back_poupulates
    created_by_user: Mapped[Optional['TblUser']] = relationship('TblUser', foreign_keys=[created_by_user_id])
    deleted_by_user: Mapped[Optional['TblUser']] = relationship('TblUser', foreign_keys=[deleted_by_user_id])
    updated_by_user: Mapped[Optional['TblUser']] = relationship('TblUser', foreign_keys=[updated_by_user_id])


class LkpAcademicSession(Base):
    __tablename__ = 'lkp_academic_session'
    __table_args__ = (
        ForeignKeyConstraint(['created_by_user_id'], ['tbl_user.id'], ondelete='SET NULL', name='fk_created_by'),
        ForeignKeyConstraint(['updated_by_user_id'], ['tbl_user.id'], ondelete='SET NULL', name='fk_updated_by'),
        PrimaryKeyConstraint('id', name='lkp_academic_session_pkey'),
        UniqueConstraint('session', name='lkp_academic_session_session_key')
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session: Mapped[str] = mapped_column(String(256), nullable=False)
    start_date: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    tentative_end_date: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, nullable=False, server_default=text('CURRENT_TIMESTAMP'))
    status: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('true'))
    actual_end_date: Mapped[Optional[datetime.date]] = mapped_column(Date)
    remarks: Mapped[Optional[str]] = mapped_column(Text)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(Integer)
    updated_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    updated_by_user_id: Mapped[Optional[int]] = mapped_column(Integer)
    # Forward relationships only - no back_poupulates
    created_by_user: Mapped[Optional['TblUser']] = relationship('TblUser', foreign_keys=[created_by_user_id])
    updated_by_user: Mapped[Optional['TblUser']] = relationship('TblUser', foreign_keys=[updated_by_user_id])

class LkpCourse(Base):
    __tablename__ = 'lkp_course'
    __table_args__ = (
        ForeignKeyConstraint(['created_by_user_id'], ['tbl_user.id'], ondelete='SET NULL', name='fk_created_by'),
        ForeignKeyConstraint(['updated_by_user_id'], ['tbl_user.id'], ondelete='SET NULL', name='fk_updated_by'),
        PrimaryKeyConstraint('id', name='lkp_course_pkey'),
        UniqueConstraint('course', name='lkp_course_course_key'),
        UniqueConstraint('course_code', name='lkp_course_course_code_key')
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    course_code: Mapped[str] = mapped_column(String(16), nullable=False)
    course: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, nullable=False, server_default=text('CURRENT_TIMESTAMP'))
    status: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('true'))
    prerequisite_course_ids: Mapped[Optional[list[int]]] = mapped_column(ARRAY(Integer()))
    created_by_user_id: Mapped[Optional[int]] = mapped_column(Integer)
    updated_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    updated_by_user_id: Mapped[Optional[int]] = mapped_column(Integer)
    # Forward relationships only - no back_poupulates
    created_by_user: Mapped[Optional['TblUser']] = relationship('TblUser', foreign_keys=[created_by_user_id])
    updated_by_user: Mapped[Optional['TblUser']] = relationship('TblUser', foreign_keys=[updated_by_user_id])


class TblClassroom(Base):
    __tablename__ = 'tbl_classroom'
    __table_args__ = (
        CheckConstraint('exam_weight >= 0 AND exam_weight <= 100', name='chk_exam_weight'),
        CheckConstraint('homework_weight >= 0 AND homework_weight <= 100', name='chk_homework_weight'),
        CheckConstraint('quiz_weight >= 0 AND quiz_weight <= 100', name='chk_quiz_weight'),
        ForeignKeyConstraint(['course_id'], ['lkp_course.id'], ondelete='CASCADE', name='fk_course'),
        ForeignKeyConstraint(['created_by_user_id'], ['tbl_user.id'], ondelete='SET NULL', name='fk_created_by'),
        ForeignKeyConstraint(['deleted_by_user_id'], ['tbl_user.id'], ondelete='SET NULL', name='fk_deleted_by'),
        ForeignKeyConstraint(['instructor_id'], ['tbl_user.id'], ondelete='CASCADE', name='fk_instructor'),
        ForeignKeyConstraint(['session_id'], ['lkp_academic_session.id'], ondelete='CASCADE', name='fk_session'),
        ForeignKeyConstraint(['updated_by_user_id'], ['tbl_user.id'], ondelete='SET NULL', name='fk_updated_by'),
        PrimaryKeyConstraint('id', name='tbl_classroom_pkey')
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(Integer, nullable=False)
    course_id: Mapped[int] = mapped_column(Integer, nullable=False)
    fee: Mapped[int] = mapped_column(Integer, nullable=False)
    instructor_id: Mapped[int] = mapped_column(Integer, nullable=False)
    class_capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, nullable=False, server_default=text('CURRENT_TIMESTAMP'))
    status: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('true'))
    classroom_code: Mapped[Optional[str]] = mapped_column(String(32))
    students_enrolled: Mapped[Optional[int]] = mapped_column(Integer)
    homework_weight: Mapped[Optional[int]] = mapped_column(SmallInteger)
    quiz_weight: Mapped[Optional[int]] = mapped_column(SmallInteger)
    exam_weight: Mapped[Optional[int]] = mapped_column(SmallInteger)
    pass_score: Mapped[Optional[int]] = mapped_column(SmallInteger)
    remarks: Mapped[Optional[str]] = mapped_column(Text)
    start_time: Mapped[Optional[datetime.time]] = mapped_column(Time)
    end_time: Mapped[Optional[datetime.time]] = mapped_column(Time)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(Integer)
    updated_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    updated_by_user_id: Mapped[Optional[int]] = mapped_column(Integer)
    deleted_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    deleted_by_user_id: Mapped[Optional[int]] = mapped_column(Integer)
    # Forward relationships only - no back_poupulates
    course: Mapped['LkpCourse'] = relationship('LkpCourse')
    created_by_user: Mapped[Optional['TblUser']] = relationship('TblUser', foreign_keys=[created_by_user_id])
    deleted_by_user: Mapped[Optional['TblUser']] = relationship('TblUser', foreign_keys=[deleted_by_user_id])
    instructor: Mapped['TblUser'] = relationship('TblUser', foreign_keys=[instructor_id])
    session: Mapped['LkpAcademicSession'] = relationship('LkpAcademicSession')
    updated_by_user: Mapped[Optional['TblUser']] = relationship('TblUser', foreign_keys=[updated_by_user_id])



class TblEnrolment(Base):
    __tablename__ = 'tbl_enrolment'
    __table_args__ = (
        ForeignKeyConstraint(['classroom_id'], ['tbl_classroom.id'], ondelete='CASCADE', name='fk_classroom'),
        ForeignKeyConstraint(['created_by_user_id'], ['tbl_user.id'], ondelete='SET NULL', name='fk_created_by'),
        ForeignKeyConstraint(['deleted_by_user_id'], ['tbl_user.id'], ondelete='SET NULL', name='fk_deleted_by'),
        ForeignKeyConstraint(['student_id'], ['tbl_user.id'], ondelete='CASCADE', name='fk_student'),
        ForeignKeyConstraint(['updated_by_user_id'], ['tbl_user.id'], ondelete='SET NULL', name='fk_updated_by'),
        PrimaryKeyConstraint('id', name='tbl_enrolment_pkey')
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(Integer, nullable=False)
    classroom_id: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, nullable=False, server_default=text('CURRENT_TIMESTAMP'))
    status: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text('true'))
    homework_score: Mapped[Optional[float]] = mapped_column(Double(53))
    quiz_score: Mapped[Optional[float]] = mapped_column(Double(53))
    exam_score: Mapped[Optional[float]] = mapped_column(Double(53))
    total_score: Mapped[Optional[float]] = mapped_column(Double(53))
    passed: Mapped[Optional[bool]] = mapped_column(Boolean)
    remarks: Mapped[Optional[str]] = mapped_column(Text)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(Integer)
    updated_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    updated_by_user_id: Mapped[Optional[int]] = mapped_column(Integer)
    deleted_at: Mapped[Optional[datetime.datetime]] = mapped_column(DateTime)
    deleted_by_user_id: Mapped[Optional[int]] = mapped_column(Integer)
    # Forward relationships only - no back_poupulates
    classroom: Mapped['TblClassroom'] = relationship('TblClassroom')
    created_by_user: Mapped[Optional['TblUser']] = relationship('TblUser', foreign_keys=[created_by_user_id])
    deleted_by_user: Mapped[Optional['TblUser']] = relationship('TblUser', foreign_keys=[deleted_by_user_id])
    student: Mapped['TblUser'] = relationship('TblUser', foreign_keys=[student_id])
    updated_by_user: Mapped[Optional['TblUser']] = relationship('TblUser', foreign_keys=[updated_by_user_id])
