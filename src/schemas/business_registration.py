# src/schemas/business_registration.py
"""
Schema cho Giấy chứng nhận đăng ký doanh nghiệp (ĐKKD).
Field names dùng tiếng Việt — đã thống nhất với FE.
"""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class AddressDetail(BaseModel):
    """Chi tiết địa chỉ tách cấu trúc (province/district/ward level)."""
    country: Optional[str] = Field(None, description="Quốc gia")
    province: Optional[str] = Field(None, description="Tỉnh/Thành phố")
    provinceCode: Optional[str] = Field(None, description="Mã tỉnh")
    district: Optional[str] = Field(None, description="Quận/Huyện")
    ward: Optional[str] = Field(None, description="Phường/Xã")
    street: Optional[str] = Field(None, description="Số nhà, đường")


class LegalRepresentative(BaseModel):
    """Người đại diện theo pháp luật."""
    hoVaTen: Optional[str] = Field(None, description="Họ và tên")
    gioiTinh: Optional[str] = Field(None, description="Giới tính (Nam/Nữ)")
    chucDanh: Optional[str] = Field(None, description="Chức danh")
    ngaySinh: Optional[str] = Field(None, description="Ngày sinh (dd/MM/yyyy)")
    quocTich: Optional[str] = Field(None, description="Quốc tịch")
    danToc: Optional[str] = Field(None, description="Dân tộc")
    loaiGiayTo: Optional[str] = Field(None, description="Loại giấy tờ (CMND/CCCD/Hộ chiếu)")
    soGiayTo: Optional[str] = Field(None, description="Số giấy tờ định danh")
    ngayCap: Optional[str] = Field(None, description="Ngày cấp giấy tờ")
    noiCap: Optional[str] = Field(None, description="Nơi cấp")
    noiDkHktt: Optional[str] = Field(None, description="Nơi đăng ký hộ khẩu thường trú (text)")
    chiTietNoiDkHktt: Optional[AddressDetail] = Field(None, description="Chi tiết nơi ĐKHKTT (structured)")
    diaChiTt: Optional[str] = Field(None, description="Địa chỉ thường trú (text)")
    chiTietDiaChiTt: Optional[AddressDetail] = Field(None, description="Chi tiết địa chỉ thường trú (structured)")


class TableJson(BaseModel):
    """Nội dung 1 bảng — hiện để trống, FE tự parse."""
    pass

    model_config = {"extra": "allow"}


class TableEntry(BaseModel):
    """Wrapper 1 bảng trong danh sách Tables."""
    TableJson: Optional[Dict[str, Any]] = Field(default_factory=dict)


class ThanhVienGopVon(BaseModel):
    """Cấu trúc thành viên góp vốn — dạng Tables theo yêu cầu FE."""
    Tables: List[TableEntry] = Field(default_factory=lambda: [TableEntry()])


class BusinessRegistration(BaseModel):
    """
    Schema cho Giấy chứng nhận đăng ký doanh nghiệp (ĐKKD).
    Field names tiếng Việt — đã thống nhất với FE (BE Spring Boot).
    """

    # ===== Thông tin doanh nghiệp =====
    maSoDoanhNghiep: Optional[str] = Field(None, description="Mã số doanh nghiệp / Mã số thuế")
    loaiHinhDoanhNghiep: Optional[str] = Field(None, description="Loại hình doanh nghiệp")
    ngayDangKy: Optional[str] = Field(None, description="Ngày đăng ký lần đầu (dd/MM/yyyy)")
    lanDangKy: Optional[str] = Field(None, description="Lần đăng ký thay đổi")
    ngayThayDoi: Optional[str] = Field(None, description="Ngày thay đổi gần nhất (dd/MM/yyyy)")
    tenDoanhNghiep: Optional[str] = Field(None, description="Tên doanh nghiệp tiếng Việt")
    tenDoanhNghiepEn: Optional[str] = Field(None, description="Tên doanh nghiệp tiếng Anh")
    tenDoanhNghiepVietTat: Optional[str] = Field(None, description="Tên viết tắt")
    diaChi: Optional[str] = Field(None, description="Địa chỉ trụ sở chính (full text)")
    dienThoai: Optional[str] = Field(None, description="Điện thoại")
    email: Optional[str] = Field(None, description="Email")
    fax: Optional[str] = Field(None, description="Fax")
    website: Optional[str] = Field(None, description="Website")

    # ===== Vốn =====
    vonDieuLe: Optional[str] = Field(None, description="Vốn điều lệ")
    menhGiaCoPhan: Optional[str] = Field(None, description="Mệnh giá cổ phần")
    tongSoCoPhan: Optional[str] = Field(None, description="Tổng số cổ phần")

    # ===== Thành viên góp vốn (FE format: Tables) =====
    thanhVienGopVon: Optional[ThanhVienGopVon] = Field(
        default_factory=lambda: ThanhVienGopVon(),
        description="Danh sách thành viên góp vốn (dạng Tables)"
    )

    # ===== Thông tin bổ sung =====
    maSoThueHkd: Optional[str] = Field(None, description="Mã số thuế HKD (thường = maSoDoanhNghiep)")

    # ===== Người đại diện pháp luật =====
    nguoiDaiDienPhapLuat: List[LegalRepresentative] = Field(
        default_factory=list,
        description="Danh sách người đại diện theo pháp luật"
    )

    # ===== Chi tiết địa chỉ trụ sở chính =====
    chiTietDiaChi: Optional[AddressDetail] = Field(None, description="Chi tiết địa chỉ trụ sở chính (structured)")

    # ===== Nơi cấp ĐKKD =====
    noiCapDkkd: Optional[str] = Field(None, description="Nơi cấp ĐKKD")
    noiCapDkkd2: Optional[str] = Field(None, description="Nơi cấp ĐKKD (bổ sung)")

    model_config = {
        "json_schema_extra": {
            "example": {
                "maSoDoanhNghiep": "0104128565",
                "loaiHinhDoanhNghiep": "công ty trách nhiệm hữu hạn",
                "ngayDangKy": "13/08/2009",
                "lanDangKy": "21",
                "ngayThayDoi": "28/03/2019",
                "tenDoanhNghiep": "CÔNG TY TNHH HỆ THỐNG THÔNG TIN FPT",
                "tenDoanhNghiepEn": "FPT INFORMATION SYSTEM CORPORATION",
                "tenDoanhNghiepVietTat": "FIS., CORP",
                "diaChi": "Tầng 22 tòa nhà Keangnam Landmark72, E6 đường Phạm Hùng, Phường Mễ Trì Quận Nam Từ Liêm, Thành phố Hà Nội, Việt Nam",
                "dienThoai": "84-4-35626000",
                "email": "contact@fis.com.vn",
                "fax": "84-4-35624850",
                "website": "www.fis.com.vn",
                "vonDieuLe": "850000000000",
                "menhGiaCoPhan": "",
                "tongSoCoPhan": "",
                "thanhVienGopVon": {
                    "Tables": [{"TableJson": {}}]
                },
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
                        "noiDkHktt": "C9, Tập thể Đại hoc Xây Dựng, Tổ 3, Phường Phương Liệt, Quận Thanh Xuân, Thành phố Hà Nội, Việt Nam",
                        "chiTietNoiDkHktt": {
                            "country": "Việt Nam",
                            "province": "Hà Nội",
                            "provinceCode": "101",
                            "district": "Thanh Xuân",
                            "ward": "Phương Liệt",
                            "street": "C9 Tập Thể Đại Hoc Xây Dựng Tổ 3",
                        },
                        "diaChiTt": "E2301, Golden Westlake, Hoàng Hoa Thám, Phường Ngọc Hà, Quận Ba Đình, Thành phố Hà Nội, Việt Nam",
                        "chiTietDiaChiTt": {
                            "country": "Việt Nam",
                            "province": "Hà Nội",
                            "provinceCode": "101",
                            "district": "Ba Đình",
                            "ward": "Ngọc Hà",
                            "street": "E2301 Golden Westlake Hoàng Hoa Thám",
                        },
                    }
                ],
                "chiTietDiaChi": {
                    "country": "Việt Nam",
                    "province": "Hà Nội",
                    "provinceCode": "101",
                    "district": "Từ Liêm",
                    "ward": "Mễ Trì",
                    "street": "Tầng 22 Tòa Nhà Keangnam Landmark72 E6 Đường Phạm Hùng",
                },
                "noiCapDkkd": "SKHĐT",
                "noiCapDkkd2": "",
            }
        }
    }
