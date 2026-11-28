from collections import Counter
from datetime import datetime

from werkzeug.exceptions import BadGateway


def aggregate_certificates(rows, today):
    certificates = {}
    for row in rows:
        cert_id = row.get("cert_id")
        if not isinstance(cert_id, str) or not cert_id:
            raise BadGateway("台账包含无效证书编号，无法统计。")
        if cert_id in certificates and certificates[cert_id] != row:
            raise BadGateway("台账存在同编号但内容不同的证书，无法统计。")
        certificates[cert_id] = row

    current_month = today.year * 12 + today.month - 1
    months = {}
    for offset in range(11, -1, -1):
        year, month_index = divmod(current_month - offset, 12)
        months[f"{year:04d}-{month_index + 1:02d}"] = 0

    statuses = Counter()
    education = Counter()
    schools = Counter()
    school_names = set()
    invalid_dates = 0
    for certificate in certificates.values():
        status = certificate.get("status")
        statuses[status if status in ("valid", "revoked") else "unknown"] += 1
        for field, distribution in (("eduction", education), ("school_name", schools)):
            value = certificate.get(field)
            label = value.strip() if isinstance(value, str) and value.strip() else "未填写"
            distribution[label] += 1
            if field == "school_name" and isinstance(value, str) and value.strip():
                school_names.add(value.strip())
        value = certificate.get("issue_date")
        try:
            if not isinstance(value, str) or len(value) != 8 or not value.isascii() or not value.isdigit():
                raise ValueError()
            issued = datetime.strptime(value, "%Y%m%d").date()
        except ValueError:
            invalid_dates += 1
            continue
        month = f"{issued.year:04d}-{issued.month:02d}"
        if month in months:
            months[month] += 1

    def distribution_rows(counter):
        return [{"name": name, "count": count} for name, count in
                sorted(counter.items(), key=lambda item: (-item[1], item[0]))]

    return {
        "summary": {
            "total": len(certificates), "valid": statuses["valid"],
            "revoked": statuses["revoked"], "unknown_status": statuses["unknown"],
            "schools": len(school_names), "invalid_issue_dates": invalid_dates,
        },
        "monthly_issues": [{"month": month, "count": count} for month, count in months.items()],
        "education": distribution_rows(education),
        "schools": distribution_rows(schools),
    }
