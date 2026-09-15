# src/schemas/business_registration.py
"""Schema for Vietnamese Business Registration Certificate (ĐKKD).
All field names use English keys for API compatibility.
"""

from typing import List, Optional
from pydantic import BaseModel, Field


class AddressDetail(BaseModel):
    """Structured address breakdown (province / district / ward level)."""
    country: Optional[str] = Field(None, description="Country name")
    province: Optional[str] = Field(None, description="Province or city name (Tỉnh/Thành phố)")
    provinceCode: Optional[str] = Field(None, description="Province administrative code")
    district: Optional[str] = Field(None, description="District name (Quận/Huyện)")
    ward: Optional[str] = Field(None, description="Ward or commune name (Phường/Xã)")
    street: Optional[str] = Field(None, description="Street address, house number")

    model_config = {
        "json_schema_extra": {
            "example": {
                "country": "Vietnam",
                "province": "Hà Nội",
                "provinceCode": "01",
                "district": "Quận Long Biên",
                "ward": "Phường Việt Hưng",
                "street": "Số nhà 16, ngách 78, ngõ 96, đường Ngô Gia Tự",
            }
        }
    }


class LegalRepresentative(BaseModel):
    """Legal representative of the company (người đại diện theo pháp luật).
    A company may have multiple legal representatives.
    """
    fullName: Optional[str] = Field(None, description="Full name (Họ và tên)")
    gender: Optional[str] = Field(None, description="Gender: Male / Female (Nam/Nữ)")
    title: Optional[str] = Field(None, description="Job title / position (Chức danh)")
    dateOfBirth: Optional[str] = Field(None, description="Date of birth dd/MM/yyyy (Ngày sinh)")
    nationality: Optional[str] = Field(None, description="Nationality (Quốc tịch)")
    ethnicity: Optional[str] = Field(None, description="Ethnicity (Dân tộc)")
    idType: Optional[str] = Field(None, description="ID document type: CCCD / CMND / Passport (Loại giấy tờ)")
    idNumber: Optional[str] = Field(None, description="ID document number (Số giấy tờ)")
    idIssueDate: Optional[str] = Field(None, description="ID issue date dd/MM/yyyy (Ngày cấp)")
    idIssuePlace: Optional[str] = Field(None, description="ID issue authority / place (Nơi cấp)")
    permanentAddress: Optional[str] = Field(None, description="Permanent residential address (Địa chỉ thường trú)")
    permanentAddressDetail: Optional[AddressDetail] = Field(None, description="Structured permanent address")

    model_config = {
        "json_schema_extra": {
            "example": {
                "fullName": "ĐỖ QUYẾT TIẾN",
                "gender": "Nam",
                "title": "Giám đốc",
                "dateOfBirth": "21/06/1977",
                "nationality": "Việt Nam",
                "ethnicity": "Kinh",
                "idType": "Căn cước công dân",
                "idNumber": "001077025553",
                "idIssueDate": "10/07/2021",
                "idIssuePlace": "Cục Cảnh sát quản lý hành chính về Trật tự xã hội",
                "permanentAddress": "10 ngách 481/1 Ngọc Lâm, Phường Ngọc Lâm, Quận Long Biên, Hà Nội",
                "permanentAddressDetail": None,
            }
        }
    }


class CapitalContributor(BaseModel):
    """Capital contributor / shareholder (thành viên góp vốn).
    Mapped from the contributor table on the ĐKKD document (8 columns).
    """
    index: Optional[int] = Field(None, description="Sequential number (STT)")
    memberName: Optional[str] = Field(None, description="Full name of member or organization (Tên thành viên)")
    nationality: Optional[str] = Field(None, description="Nationality (Quốc tịch)")
    contactAddress: Optional[str] = Field(None, description="Contact address for individual / registered address for organization")
    capitalContribution: Optional[str] = Field(None, description="Capital contribution amount in VND (Phần vốn góp)")
    ownershipRatio: Optional[str] = Field(None, description="Ownership percentage (Tỷ lệ %)")
    legalDocNumber: Optional[str] = Field(None, description="ID number for individual / business registration number for organization (Số GTPL)")
    note: Optional[str] = Field(None, description="Additional notes (Ghi chú)")

    model_config = {
        "json_schema_extra": {
            "example": {
                "index": 1,
                "memberName": "ĐỖ QUYẾT TIẾN",
                "nationality": "Việt Nam",
                "contactAddress": "Số 10, ngách 481/1 Ngọc Lâm, Phường Ngọc Lâm, Quận Long Biên, Hà Nội",
                "capitalContribution": "6.300.000.000",
                "ownershipRatio": "70.00",
                "legalDocNumber": "001077025553",
                "note": "",
            }
        }
    }


class BusinessRegistration(BaseModel):
    """
    Business Registration Certificate (Giấy chứng nhận đăng ký doanh nghiệp).
    All field names use English keys.
    """

    # ===== Company information =====
    businessRegistrationNumber: Optional[str] = Field(None, description="Business registration / tax code (Mã số doanh nghiệp)")
    companyName: Optional[str] = Field(None, description="Company name in Vietnamese (Tên doanh nghiệp tiếng Việt)")
    companyNameEn: Optional[str] = Field(None, description="Company name in English / foreign language (Tên tiếng nước ngoài)")
    companyNameAbbr: Optional[str] = Field(None, description="Abbreviated company name (Tên viết tắt)")
    businessType: Optional[str] = Field(None, description="Legal entity type: JSC / LLC / etc. (Loại hình doanh nghiệp)")
    registeredAddress: Optional[str] = Field(None, description="Registered office address — full text (Địa chỉ trụ sở chính)")
    phone: Optional[str] = Field(None, description="Phone number (Điện thoại)")
    email: Optional[str] = Field(None, description="Email address")
    fax: Optional[str] = Field(None, description="Fax number")
    website: Optional[str] = Field(None, description="Website URL")

    # ===== Registration information =====
    initialRegistrationDate: Optional[str] = Field(None, description="Initial registration date dd/MM/yyyy (Ngày đăng ký lần đầu)")
    amendmentNumber: Optional[str] = Field(None, description="Amendment sequence number (Lần đăng ký thay đổi)")
    latestAmendmentDate: Optional[str] = Field(None, description="Latest amendment date dd/MM/yyyy (Ngày thay đổi gần nhất)")
    issuingAuthority: Optional[str] = Field(None, description="Issuing authority / office (Nơi cấp ĐKKD)")

    # ===== Capital information =====
    charteredCapital: Optional[str] = Field(None, description="Chartered capital — raw text (Vốn điều lệ)")
    parValuePerShare: Optional[str] = Field(None, description="Par value per share if applicable (Mệnh giá cổ phần)")
    totalShares: Optional[str] = Field(None, description="Total number of shares if applicable (Tổng số cổ phần)")

    # ===== Legal representatives =====
    legalRepresentatives: List[LegalRepresentative] = Field(
        default_factory=list,
        description="List of legal representatives (Người đại diện theo pháp luật)"
    )

    # ===== Registered office address (structured) =====
    registeredAddressDetail: Optional[AddressDetail] = Field(
        None,
        description="Structured registered office address breakdown"
    )

    # ===== Capital contributors / shareholders =====
    capitalContributors: List[CapitalContributor] = Field(
        default_factory=list,
        description="List of capital contributors / shareholders (Danh sách thành viên góp vốn)"
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "businessRegistrationNumber": "0107303060",
                "companyName": "CÔNG TY TNHH CÔNG NGHỆ TQT",
                "companyNameEn": "TQT TECHNOLOGY COMPANY LIMITED",
                "companyNameAbbr": "TQT TECHNOLOGY CO., LTD",
                "businessType": "Công ty trách nhiệm hữu hạn hai thành viên trở lên",
                "registeredAddress": "Số nhà 16, ngách 78, ngõ 96, đường Ngô Gia Tự, Phường Việt Hưng, Quận Long Biên, Hà Nội",
                "phone": "024 6297 3399",
                "email": None,
                "fax": None,
                "website": None,
                "initialRegistrationDate": "19/01/2016",
                "amendmentNumber": "5",
                "latestAmendmentDate": "20/05/2022",
                "issuingAuthority": None,
                "charteredCapital": "9.000.000.000",
                "parValuePerShare": None,
                "totalShares": None,
                "legalRepresentatives": [
                    {
                        "fullName": "ĐỖ QUYẾT TIẾN",
                        "gender": "Nam",
                        "title": "Giám đốc",
                        "dateOfBirth": "21/06/1977",
                        "nationality": "Việt Nam",
                        "ethnicity": "Kinh",
                        "idType": "Căn cước công dân",
                        "idNumber": "001077025553",
                        "idIssueDate": "10/07/2021",
                        "idIssuePlace": "Cục Cảnh sát quản lý hành chính về Trật tự xã hội",
                        "permanentAddress": "10 ngách 481/1 Ngọc Lâm, Phường Ngọc Lâm, Quận Long Biên, Hà Nội",
                        "permanentAddressDetail": None,
                    }
                ],
                "registeredAddressDetail": None,
                "capitalContributors": [
                    {
                        "index": 1,
                        "memberName": "ĐỖ QUYẾT TIẾN",
                        "nationality": "Việt Nam",
                        "contactAddress": "Số 10, ngách 481/1 Ngọc Lâm, Phường Ngọc Lâm, Quận Long Biên, Hà Nội",
                        "capitalContribution": "6.300.000.000",
                        "ownershipRatio": "70.00",
                        "legalDocNumber": "001077025553",
                        "note": "",
                    },
                    {
                        "index": 2,
                        "memberName": "ĐỖ MẠNH HOÀN",
                        "nationality": "Việt Nam",
                        "contactAddress": "Số 10, ngách 481/1 Ngọc Lâm, Phường Ngọc Lâm, Quận Long Biên, Hà Nội",
                        "capitalContribution": "2.700.000.000",
                        "ownershipRatio": "30.00",
                        "legalDocNumber": "001042011098",
                        "note": "",
                    }
                ]
            }
        }
    }
