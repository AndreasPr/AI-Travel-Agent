"""Transactional Postgres upserts; no deletion of other cities or source pages."""
from datetime import datetime
from sqlalchemy import Table, Column, Text, Float, Numeric, Integer, DateTime, JSON, MetaData, func
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR, insert
from pgvector.sqlalchemy import Vector

metadata = MetaData()
text_fields = ('id city country neighborhood_listed neighborhood_effective category name alt_name address coord_source coord_quality '
               'hours_text hours_status price_kind price_currency price_raw price_tier url description tags_confidence wikidata_id '
               'last_edit source_title source_url source_revision_id license phone').split()
places = Table('places', metadata, *(Column(name, Text, primary_key=name == 'id') for name in text_fields),
    Column('lat', Float), Column('lon', Float), Column('price_min', Numeric), Column('price_max', Numeric),
    Column('price_as_of_year', Integer), Column('hours_json', JSON), Column('district_center', JSON),
    Column('interest_tags', ARRAY(Text)), Column('flags', ARRAY(Text)), Column('retrieved_at', DateTime(timezone=True)),
    Column('search_text', TSVECTOR), Column('embedding', Vector(384)))


def upsert(connection, rows):
    for row in rows:
        row = dict(row)
        if isinstance(row['retrieved_at'], str):
            row['retrieved_at'] = datetime.fromisoformat(row['retrieved_at'])
        search = ' '.join(row.get(key) or '' for key in ('name', 'alt_name', 'neighborhood_listed', 'neighborhood_effective', 'description'))
        row['search_text'] = func.to_tsvector('simple', search)
        stmt = insert(places).values(**row)
        connection.execute(stmt.on_conflict_do_update(index_elements=['id'], set_={key: getattr(stmt.excluded, key) for key in row if key != 'id'}))
