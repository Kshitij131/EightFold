from typing import List, Optional

from pydantic import BaseModel, Field


class Location(BaseModel):
    city: Optional[str] = None
    region: Optional[str] = None
    country: Optional[str] = None


class Skill(BaseModel):
    name: str
    evidence_snippet: Optional[str] = None


class Experience(BaseModel):
    company: Optional[str] = None
    title: Optional[str] = None
    start: Optional[str] = None
    end: Optional[str] = None
    summary: Optional[str] = None
    evidence_snippet: Optional[str] = None


class Education(BaseModel):
    institution: Optional[str] = None
    degree: Optional[str] = None
    field: Optional[str] = None
    end_year: Optional[int] = None
    evidence_snippet: Optional[str] = None


class CandidateProfile(BaseModel):
    full_name: Optional[str] = None
    emails: List[str] = []
    phones: List[str] = []
    location: Optional[Location] = None
    years_experience: Optional[int] = None
    skills: List[Skill] = Field(default_factory=list)
    experience: List[Experience] = []
    education: List[Education] = []
    headline: Optional[str] = None
    linkedin_url: Optional[str] = None
    github_url: Optional[str] = None
