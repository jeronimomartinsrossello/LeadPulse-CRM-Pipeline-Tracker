import os
from typing import Optional, Literal
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException,status,Response
from pydantic import BaseModel, Field, field_validator
import psycopg
from psycopg.rows import dict_row
from datetime import datetime


load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

app = FastAPI(title= "LeadPulse CRM API", version = "0.1.0")

class CompanyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    industry: Optional[str] = Field(default = None, max_length=100)
    phone: Optional[str] = Field(default = None, max_length=20)
    website: Optional[str] = Field(default = None, max_length=200)
    address: Optional[str] = Field(default = None, max_length=255)

class CompanyResponse(BaseModel):
    id: int
    name: str
    industry: Optional[str] = None
    phone: Optional[str] = None
    website: Optional[str] = None
    address: Optional[str] = None

LeadStatus = Literal['NEW', 'CONTACTED', 'QUALIFIED', 'PROPOSAL',
    'WON', 'LOST']

InteractionType = Literal['EMAIL', 'CALL', 'MEETING', 'OTHER']

class InteractionCreate(BaseModel):
    interaction_type: InteractionType
    notes: Optional[str] = Field(default = None, max_length=1000)
    created_at: Optional [datetime] = None
    
class InteractionResponse(BaseModel):
    id: int
    lead_id: int
    interaction_type: InteractionType
    notes: Optional[str] = None
    created_at: datetime

class LeadPatch(BaseModel):
    status: Optional[LeadStatus] = None

    @field_validator("status", mode="before")
    @classmethod
    def uppercase_status(cls, value):
        if isinstance(value, str):
            return value.strip().upper()
        return value    

class LeadCreate(BaseModel):
    company_id : int
    full_name: str = Field(..., min_length = 1, max_length=100)
    email: Optional[str] = Field(default = None, max_length=100)
    phone: Optional[str] = Field(default = None, max_length=20)
    role_title: Optional[str] = Field(default = None, max_length=100)
    status: LeadStatus = Field(default = 'NEW')
    estimated_value: Optional[float] = Field(default = None, ge=0)
    notes: Optional[str] = Field(default = None, max_length=500)
    
    @field_validator("status", mode="before")
    @classmethod
    def uppercase_status(cls, value):
        if isinstance(value, str):
            return value.strip().upper()
        return value  
    
class LeadResponse(BaseModel):
    id: int
    company_id: int
    full_name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    role_title: Optional[str] = None
    estimated_value: Optional[float] = None
    status: LeadStatus
    notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime

def get_db_connection():
    if not DATABASE_URL:
        raise RuntimeError('DATABASE_URL is not configured')
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)

@app.get('/health')
def health_check():
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute('SELECT 1 as ok')
                result = cur.fetchone()
        return {"status": "ok",
                "database": "connected",
                'db_check': result["ok"],
                }
    
    except Exception as exc:
        raise HTTPException(
            status_code = 500,
            detail = f"Database connection failed: {str(exc)}",
        )
        
@app.get('/companies/{company_id}', response_model=CompanyResponse)
def get_company(company_id: int):
    query = """
    SELECT id, name, industry, website, phone, email, address
    FROM companies
    WHERE id = %s;"""
    
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query,(company_id,))
                company = cur.fetchone()
                
        if not company:
            raise HTTPException(
                status_code = status.HTTP_404_NOT_FOUND,
                detail = f"Company with id {company_id} not found."
            )
            
        return company
    
    except HTTPException:
        raise 
    except psycopg.Error as exc:
        raise HTTPException(
            status_code = status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail= f"Database error while retrieving company: {exc.pgerror or str(exc)}"
        )

@app.get('/companies', response_model=list[CompanyResponse])
def list_companies():
    query = """
    SELECT id, name, industry, website, phone, email, address
    FROM companies
    ORDER by name;"""
    
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query)
                companies = cur.fetchall()
        return companies
    
    except psycopg.Error as exc:
        raise HTTPException(
            status_code = status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail = f"Database error shile listing companies: {exc.pgerror or str(exc)}"
        )   
        

@app.get('/leads/', response_model= list[LeadResponse])
def get_leads():
    query = """
    SELECT id,
    company_id,
    full_name,
    email,
    phone,
    role_title,
    estimated_value,
    status,
    notes,
    created_at,
    updated_at
    FROM leads
    ORDER BY id;"""
    
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query)
                leads = cur.fetchall()
            
        return leads
    
    except psycopg.Error as exc:
        raise HTTPException(
            status_code = status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail = f"Database error while retrieving leads: {exc.pgerror or str(exc)}"
        )

@app.get('/leads/{lead_id}', response_model=LeadResponse)
def get_lead(lead_id: int):
    query = """
    SELECT id,
    company_id,
    full_name,
    email,
    phone,
    role_title,
    estimated_value,
    status,
    notes,
    created_at,
    updated_at
    FROM leads
    WHERE id = %s;
    """    
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query,(lead_id,))
                lead = cur.fetchone()
        return lead
    
        if lead is None:
            raise HTTPException(
                status_code = status.HTTP_404_NOT_FOUND,
                detail = f"Lead with id {lead_id} not found."
            )
    except HTTPException:
        raise
    
    except psycopg.Error as exc:
        raise HTTPException(
            status_code = status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail = f"Database error while retrieving lead: {exc.pgerror or str(exc)}"
        )

@app.post('/companies', response_model=CompanyResponse, status_code=status.HTTP_201_CREATED)
def create_company(company: CompanyCreate):
    query = """
    INSERT INTO companies (name, industry, website, phone, email, address)
    VALUES (%s, %s, %s, %s, %s, %s)
    RETURNING id, name, industry, website, phone, email, address;"""
    
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query,(company.name, company.industry, company.website, company.phone, company.email, company.address))
                created = cur.fetchone()
            conn.commit()
        return created
    except psycopg.errors.UniqueViolation:
        raise HTTPException(
            status_code = status.HTTP_409_CONFLICT,
            detail=" A company with those unique attributes already exists.",
        )
    
    except psycopg.Error as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Database error while creating company: {exc.pgerror or str(exc)}"
        )
        
@app.post('/leads', response_model=LeadResponse, status_code=status.HTTP_201_CREATED)
def create_lead(lead: LeadCreate):
    query= """
    INSERT INTO leads (company_id, full_name, email, phone, role_title, status,estimated_value,notes, created_at, updated_at)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
    RETURNING id,company_id, full_name, email, phone, role_title,status, estimated_value, status, notes, created_at, updated_at;"""
    
    values = (lead.company_id, lead.full_name, lead.email, lead.phone, lead.role_title, lead.status, lead.estimated_value, lead.notes, datetime.utcnow(), datetime.utcnow())
    
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query,values)
                created = cur.fetchone()
        return created
    
    except psycopg.errors.ForeignKeyViolation:
        raise HTTPException(
            status_code = status.HTTP_404_NOT_FOUND,
            detail = f"Company with id {lead.company_id} not found. Cannot create lead for non-existent company."
        ) 
    except psycopg.errors.UniqueViolation:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail= f'Lead with this {lead.email} already exists for company with id {lead.company_id}.',
        )
    except psycopg.Error as exc:
        detail_msg = exc.diag.message_primary or str(exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database error while creating lead: {detail_msg}",
        ) from exc
        
@app.post('/leads/{lead_id}/interactions', response_model=InteractionResponse, status_code=status.HTTP_201_CREATED)
def create_interaction(lead_id: int, interaction: InteractionCreate):
    query = """
    INSERT INTO interactions (lead_id, interaction_type, notes, created_at)
    VALUES (%s, %s, %s, %s)
    RETURNING id, lead_id, interaction_type, notes, created_at;"""
     
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query,(lead_id, interaction.interaction_type, interaction.notes, interaction.created_at or datetime.utcnow(),
                                   interaction.updated_at or datetime.utcnow()))
                row = cur.fetchone()
        return {
                "id": row[0],
                "lead_id": row[1],
                "interaction_type": row[2],
                "notes": row[3],
                "created_at": row[4],
                "updated_at": row[5]
            }   
    except psycopg.errors.ForeignKeyViolation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Lead with id {lead_id} not found. Cannot create interaction for non-existent lead.",
        ) from exc
    except psycopg.Error as exc:
        detail_msg = exc.diag.message_primary or str(exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database error while creating interaction: {detail_msg}",
        ) from exc

@app.delete('/companies/{company_id}', status_code=status.HTTP_204_NO_CONTENT)
def delete_company(company_id: int):
    query = """
    DELETE FROM companies
    WHERE id = %s
    RETURNING id;
    """
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (company_id,))
                deleted = cur.fetchone()
            conn.commit()
                
            if not deleted:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail= f'Company with id {company_id} not found'
                    )   
        return Response(status_code = status.HTTP_204_NO_CONTENT)
    
    except HTTPException:
        raise 
    except psycopg.errors.ForeignKeyViolation as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot delete company with id {company_id} due to associated leads",
        )
    except psycopg.Error as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Database error while deleting company: {exc.pgerror or str(exc)}'
        )
        
@app.delete('/leads/{lead_id}', status_code=status.HTTP_204_NO_CONTENT)
def delete_lead(lead_id: int):
    query= """
    DELETE FROM leads
    WHERE id = %s
    RETURNING id;
    """
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (lead_id,))
                deleted = cur.fetchone()
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail= f'Lead with id {lead_id} not found'
                )
        return None
    except HTTPException:
        raise
    except psycopg.Error as exc:
        detail_msg = exc.diag.message_primary or str(exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Database error while deleting lead: {detail_msg}',
            )
        
@app.patch('/leads/{lead_id}', response_model=LeadResponse)
def update_lead(lead_id: int, lead: LeadCreate):
    query = """
    UPDATE leads
    SET company_id = %s,
        full_name = %s,
        email = %s,
        phone = %s,
        role_title = %s,
        estimated_value = %s,
        notes = %s,
        updated_at = NOW()
    WHERE id = %s
    RETURNING id, company_id, full_name, email, phone, role_title, estimated_value, status, notes, created_at, updated_at;
    """
    
    values = (lead.company_id, lead.full_name, lead.email, lead.phone, lead.role_title, lead.status, lead.estimated_value, lead.notes, lead_id)
    
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, values)
                updated_lead = cur.fetchone()
                
        if not updated_lead:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f'Lead with id {lead_id} not found'
            )
        
        return updated_lead
    
    except HTTPException:
        raise
    except psycopg.errors.ForeignKeyViolation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f'Company with id {lead.company_id} not found. Cannot update lead for non-existent company.'
        )
    except psycopg.Error as exc:
        detail_msg = exc.diag.message_primary or str(exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Database error while updating lead: {detail_msg}',
        )