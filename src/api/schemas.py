"""Request/response models of the HTTP API."""
from typing import Any, Optional

from pydantic import BaseModel, Field


class CCCDRealtimeRequest(BaseModel):
    """Request model for realtime CCCD OCR with base64 images"""
    front_image: str  # base64, plain or data URL
    back_image: Optional[str] = None
    timeout_seconds: Optional[int] = None


class DKKDResponse(BaseModel):
    """Response envelope for /ocr-dkkd (FE contract)."""
    status: int = Field(..., description="HTTP-style status code: 200 = success, 500 = error")
    message: str = Field(..., description="Status message")
    data: Optional[Any] = Field(None, description="Structured extraction result — see BusinessRegistration schema")
    rawText: Optional[str] = Field(None, description="Raw OCR text for debugging")

    model_config = {
        "json_schema_extra": {
            "example": {
                "status": 200,
                "message": "Thành công",
                "data": {
                    "maSoDoanhNghiep": "0104128565",
                    "loaiHinhDoanhNghiep": "công ty trách nhiệm hữu hạn",
                    "ngayDangKy": "13/08/2009",
                    "lanDangKy": "21",
                    "ngayThayDoi": "28/03/2019",
                    "tenDoanhNghiep": "CÔNG TY TNHH HỆ THỐNG THÔNG TIN FPT",
                    "tenDoanhNghiepEn": "FPT INFORMATION SYSTEM CORPORATION",
                    "tenDoanhNghiepVietTat": "FIS., CORP",
                    "diaChi": "Tầng 22 tòa nhà Keangnam Landmark72, E6 đường Phạm Hùng, Phường Mễ Trì, Quận Nam Từ Liêm, Thành phố Hà Nội, Việt Nam",
                    "dienThoai": "84-4-35626000",
                    "email": "contact@fis.com.vn",
                    "fax": "84-4-35624850",
                    "website": "www.fis.com.vn",
                    "vonDieuLe": "850000000000",
                    "menhGiaCoPhan": "",
                    "tongSoCoPhan": "",
                    "thanhVienGopVon": {"Tables": [{"TableJson": {}}]},
                    "maSoThueHkd": "0104128565",
                    "nguoiDaiDienPhapLuat": [
                        {
                            "hoVaTen": "DƯƠNG DŨNG TRIỀU",
                            "gioiTinh": "Nam",
                            "chucDanh": "Chủ tịch hội đồng thành viên",
                            "ngaySinh": "10/06/1973",
                            "quocTich": "Việt Nam",
                            "danToc": "Kinh",
                            "loaiGiayTo": "CMND",
                            "soGiayTo": "011674617",
                            "ngayCap": "07/06/2007",
                            "noiCap": "Công an Thành phố Hà Nội",
                            "noiDkHktt": "C9, Tập thể Đại hoc Xây Dựng, Tổ 3, Phường Phương Liệt, Quận Thanh Xuân, Hà Nội",
                            "chiTietNoiDkHktt": {"country": "Việt Nam", "province": "Hà Nội", "provinceCode": "101", "district": "Thanh Xuân", "ward": "Phương Liệt", "street": "C9 Tập Thể Đại Hoc Xây Dựng Tổ 3"},
                            "diaChiTt": "E2301, Golden Westlake, Hoàng Hoa Thám, Phường Ngọc Hà, Quận Ba Đình, Hà Nội",
                            "chiTietDiaChiTt": {"country": "Việt Nam", "province": "Hà Nội", "provinceCode": "101", "district": "Ba Đình", "ward": "Ngọc Hà", "street": "E2301 Golden Westlake Hoàng Hoa Thám"},
                        }
                    ],
                    "chiTietDiaChi": {"country": "Việt Nam", "province": "Hà Nội", "provinceCode": "101", "district": "Từ Liêm", "ward": "Mễ Trì", "street": "Tầng 22 Tòa Nhà Keangnam Landmark72 E6 Đường Phạm Hùng"},
                    "noiCapDkkd": "SKHĐT",
                    "noiCapDkkd2": "",
                }
            }
        }
    }
