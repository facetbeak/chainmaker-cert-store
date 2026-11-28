/*
Copyright (C) BABEC. All rights reserved.
Copyright (C) THL A29 Limited, a Tencent company. All rights reserved.

SPDX-License-Identifier: Apache-2.0
*/

package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"unsafe"

	"chainmaker/pb/protogo"
	"chainmaker/sandbox"
	"chainmaker/sdk"
)

// 证书状态常量
const (
	StatusValid   = "valid"   // 有效
	StatusRevoked = "revoked" // 已撤销
)

// Certificate 完整证书结构（包含 7 个核心信息）
type Certificate struct {
	StudentID  string `json:"student_id"`  // 学生 ID
	Name       string `json:"name"`        // 学生姓名
	Education  string `json:"eduction"`    // 学历层次（本科/硕士等）
	SchoolName string `json:"school_name"` // 学校名称

	Major          string `json:"major"`           // 专业
	IssueDate      string `json:"issue_date"`      // 颁发时间（格式：YYYYMMDD）
	GraduationDate string `json:"graduation_date"` // 毕业时间（格式：YYYYMMDD）
	CertID         string `json:"cert_id"`         // 证书唯一 ID
	Hash           string `json:"hash"`            // 证书内容哈希（防篡改）
	Status         string `json:"status"`          // 状态（valid/revoked）
	TransactionID  string `json:"tx_id"`           // 颁发交易 ID
	IssuerOrg      string `json:"issuer_org"`      // 颁发机构
	RevokeReason   string `json:"revoke_reason"`   // 撤销原因（仅撤销后存在）
	RevokeTxID     string `json:"revoke_tx_id"`    // 撤销交易 ID（仅撤销后存在）
}

// AuditLog 审计日志结构（仅保留必要字段，用于内部记录）
type AuditLog struct {
	Operation     string `json:"operation"`    //   操作类型（ISSUE/QUERY/REVOKE）
	UserID        string `json:"user_id"`      // 操作人 ID
	OrgID         string `json:"org_id"`       // 操作人所属机构
	Details       string `json:"details"`      // 操作详情
	TransactionID string `json:"tx_id"`        // 关联交易 ID
	BlockHeight   int    `json:"block_height"` // 区块高度（链上时序）
}

// CertContract 精简版证书合约
type CertContract struct{}

// InitContract 初始化合约
func (c *CertContract) InitContract() protogo.Response {
	if sdk.Instance == nil {
		return sdk.Error("SDK 初始化失败")
	}
	return sdk.Success([]byte("证书学历存证系统合约初始化成功"))
}

// UpgradeContract 合约升级
func (c *CertContract) UpgradeContract() protogo.Response {
	return sdk.Success([]byte("证书学历存证系统合约升级成功"))
}

// InvokeContract 路由合约方法（移除验证和审计日志查询，新增列表功能）
func (c *CertContract) InvokeContract(method string) protogo.Response {
	if sdk.Instance == nil {
		return sdk.Error("合约调用失败：SDK 实例未初始化")
	}
	switch method {
	case "issueCertificate":
		return c.issueCertificate()
	case "queryCertificate":
		return c.queryCertificate()
	case "revokeCertificate":
		return c.revokeCertificate()
	case "listAllCertificates": // 新增：显示所有证书
		return c.listAllCertificates()
	default:
		return sdk.Error("无效方法: " + method)
	}

}

// issueCertificate 颁发新证书
func (c *CertContract) issueCertificate() protogo.Response {
	params := sdk.Instance.GetArgs()
	if params == nil {
		return sdk.Error("参数为空")
	}

	// 提取参数
	studentID := bytesToString(params["student_id"])
	name := bytesToString(params["name"])
	eduction := bytesToString(params["eduction"])
	schoolName := bytesToString(params["school_name"])
	major := bytesToString(params["major"])
	issueDate := bytesToString(params["issue_date"])
	graduationDate := bytesToString(params["graduation_date"])

	// 参数校验
	if studentID == "" || name == "" || eduction == "" || schoolName == "" ||
		major == "" || issueDate == "" || graduationDate == "" {
		return sdk.Error("参数不完整，需包含：student_id、name、eduction、school_name、major、issue_date、graduation_date")
	}

	// 获取链上信息
	creatorOrg, err := sdk.Instance.GetCreatorOrgId()
	if err != nil || creatorOrg == "" {
		return sdk.Error("获取创建者机构 ID 失败: " + safeErrorMsg(err))
	}

	txID, err := sdk.Instance.GetTxId()
	if err != nil || txID == "" {
		return sdk.Error("获取交易 ID 失败: " + safeErrorMsg(err))
	}
	txIDPrefix := txID
	if len(txID) > 8 {
		txIDPrefix = txID[:8]
	}

	blockHeight, err := sdk.Instance.GetBlockHeight()
	if err != nil || blockHeight < 0 {
		return sdk.Error("获取区块高度失败: " + safeErrorMsg(err))
	}

	// 生成证书 ID
	certID := fmt.Sprintf("cert_%s_%s", studentID, txIDPrefix)

	// 构建证书
	cert := Certificate{
		StudentID:      studentID,
		Name:           name,
		Education:      eduction,
		SchoolName:     schoolName,
		Major:          major,
		IssueDate:      issueDate,
		GraduationDate: graduationDate,
		CertID:         certID,
		Status:         StatusValid,
		TransactionID:  txID,

		IssuerOrg: creatorOrg,
	}

	// 序列化证书
	certBytes, err := json.Marshal(cert)
	if err != nil {
		return sdk.Error("证书序列化失败: " + safeErrorMsg(err))
	}

	// 计算哈希
	cert.Hash = calculateHash(certBytes)

	// 重新序列化
	certBytes, err = json.Marshal(cert)
	if err != nil {
		return sdk.Error("证书二次序列化失败: " + safeErrorMsg(err))
	}

	// 存储证书（双键存储）
	storageKeyByStudent := fmt.Sprintf("student_%s_name_%s", studentID, name)
	storageKeyByCertID := fmt.Sprintf("certid_%s", certID)

	if err := sdk.Instance.PutStateByte("certificates", storageKeyByStudent, certBytes); err != nil {
		return sdk.Error("存储学生证书失败: " + safeErrorMsg(err))
	}
	if err := sdk.Instance.PutStateByte("certificates", storageKeyByCertID, certBytes); err != nil {
		return sdk.Error("存储证书索引失败: " + safeErrorMsg(err))
	}

	// 记录审计日志
	c.logAudit("ISSUE", studentID, creatorOrg, fmt.Sprintf("颁发证书：%s", certID), txID, blockHeight)

	// 发送事件
	if len(certID) > 0 && len(studentID) > 0 {
		sdk.Instance.EmitEvent("certificate_issued", []string{certID, studentID})
	}

	return sdk.Success([]byte(fmt.Sprintf("证书颁发成功，证书 ID: %s", certID)))
}

// queryCertificate 查询证书（按学生 ID+姓名或证书 ID）
func (c *CertContract) queryCertificate() protogo.Response {
	params := sdk.Instance.GetArgs()
	if params == nil {
		return sdk.Error("参数为空")
	}

	studentID := bytesToString(params["student_id"])
	name := bytesToString(params["name"])
	certID := bytesToString(params["cert_id"])

	// 校验查询条件（二选一）
	if (studentID == "" || name == "") && certID == "" {
		return sdk.Error("查询参数不完整，需提供（student_id+name）或 cert_id")
	}

	// 构建查询键
	var storageKey string
	if certID != "" {
		storageKey = fmt.Sprintf("certid_%s", certID)
	} else {
		storageKey = fmt.Sprintf("student_%s_name_%s", studentID, name)
	}

	// 查询证书
	certBytes, err := sdk.Instance.GetStateByte("certificates", storageKey)
	if err != nil {
		return sdk.Error("查询证书失败: " + safeErrorMsg(err))
	}
	if certBytes == nil || len(certBytes) == 0 {
		return sdk.Error("未找到对应证书：" + storageKey)
	}

	// 解析证书
	var cert Certificate
	if err := json.Unmarshal(certBytes, &cert); err != nil {
		return sdk.Error("证书解析失败: " + safeErrorMsg(err))
	}

	// 记录审计日志
	creatorOrg, _ := sdk.Instance.GetCreatorOrgId()
	txID, _ := sdk.Instance.GetTxId()
	blockHeight, _ := sdk.Instance.GetBlockHeight()
	c.logAudit("QUERY", studentID, creatorOrg, fmt.Sprintf("查询证书：%s", cert.CertID), txID, blockHeight)

	return sdk.Success(certBytes)
}

// revokeCertificate 撤销证书
func (c *CertContract) revokeCertificate() protogo.Response {
	params := sdk.Instance.GetArgs()
	if params == nil {
		return sdk.Error("参数为空")
	}

	certID := bytesToString(params["cert_id"])
	revokeReason := bytesToString(params["revoke_reason"])
	operatorID := bytesToString(params["operator_id"])

	// 校验参数
	if certID == "" || revokeReason == "" || operatorID == "" {
		return sdk.Error("参数不完整，需包含 cert_id、revoke_reason、operator_id")
	}

	// 查询证书
	storageKey := fmt.Sprintf("certid_%s", certID)
	certBytes, err := sdk.Instance.GetStateByte("certificates", storageKey)
	if err != nil {
		return sdk.Error("查询证书失败: " + safeErrorMsg(err))
	}
	if certBytes == nil {
		return sdk.Error("未找到证书：" + certID)
	}

	// 解析证书
	var cert Certificate
	if err := json.Unmarshal(certBytes, &cert); err != nil {
		return sdk.Error("证书解析失败: " + safeErrorMsg(err))
	}

	// 检查是否已撤销
	if cert.Status == StatusRevoked {
		return sdk.Error("证书已撤销：" + certID)
	}

	// 获取链上信息
	txID, err := sdk.Instance.GetTxId()
	if err != nil || txID == "" {
		return sdk.Error("获取交易 ID 失败: " + safeErrorMsg(err))
	}
	creatorOrg, _ := sdk.Instance.GetCreatorOrgId()
	blockHeight, _ := sdk.Instance.GetBlockHeight()

	// 更新证书状态
	cert.Status = StatusRevoked
	cert.RevokeReason = revokeReason
	cert.RevokeTxID = txID

	// 重新计算哈希
	tempCert := cert
	tempCert.Hash = ""
	tempBytes, _ := json.Marshal(tempCert)
	cert.Hash = calculateHash(tempBytes)

	// 序列化更新后的证书
	updatedCertBytes, err := json.Marshal(cert)
	if err != nil {
		return sdk.Error("更新后证书序列化失败: " + safeErrorMsg(err))
	}

	// 更新存储（双键同步更新）
	storageKeyByStudent := fmt.Sprintf("student_%s_name_%s", cert.StudentID, cert.Name)
	if err := sdk.Instance.PutStateByte("certificates", storageKey, updatedCertBytes); err != nil {
		return sdk.Error("更新证书失败: " + safeErrorMsg(err))
	}
	if err := sdk.Instance.PutStateByte("certificates", storageKeyByStudent, updatedCertBytes); err != nil {
		return sdk.Error("更新证书索引失败: " + safeErrorMsg(err))
	}

	// 记录审计日志
	c.logAudit("REVOKE", operatorID, creatorOrg, fmt.Sprintf("撤销证书：%s，原因：%s", certID, revokeReason), txID, blockHeight)

	// 发送事件
	sdk.Instance.EmitEvent("certificate_revoked", []string{certID, cert.StudentID})

	return sdk.Success([]byte(fmt.Sprintf("证书撤销成功，证书 ID: %s", certID)))
}

// listAllCertificates 新增功能：显示所有学历证书（去重）
func (c *CertContract) listAllCertificates() protogo.Response {

	// 获取证书存储的迭代器
	iter, err := sdk.Instance.NewIteratorPrefixWithKey("certificates")
	if err != nil {
		return sdk.Error("获取证书迭代器失败: " + safeErrorMsg(err))
	}
	defer func() {
		if iter != nil {
			iter.Close() // 确保资源释放
		}
	}()

	// 用 map 去重（通过 CertID 唯一标识）
	certMap := make(map[string]Certificate)

	// 遍历所有存储的证书
	for iter.HasNext() {
		_, _, certBytes, err := iter.Next()
		if err != nil {
			continue // 跳过异常数据
		}

		// 解析证书
		var cert Certificate
		if err := json.Unmarshal(certBytes, &cert); err != nil {
			continue // 跳过格式错误的数据
		}

		// 按 CertID 去重（避免双键存储的重复数据）
		certMap[cert.CertID] = cert
	}

	// 转换为列表
	var allCerts []Certificate
	for _, cert := range certMap {
		allCerts = append(allCerts, cert)
	}

	// 序列化返回
	resultBytes, err := json.Marshal(allCerts)
	if err != nil {
		return sdk.Error("序列化证书列表失败: " + safeErrorMsg(err))
	}

	return sdk.Success(resultBytes)
}

// calculateHash 使用标准库实现 SHA256 哈希
func calculateHash(data []byte) string {
	if len(data) == 0 {
		return ""
	}
	hash := sha256.Sum256(data)
	return hex.EncodeToString(hash[:])
}

// bytesToString 安全转换 byte[]到 string
func bytesToString(b []byte) string {
	if b == nil {
		return ""
	}

	return *(*string)(unsafe.Pointer(&b))
}

// safeErrorMsg 安全处理错误信息
func safeErrorMsg(err error) string {
	if err == nil {
		return "未知错误"
	}
	return err.Error()
}

// logAudit 记录审计日志（内部使用）
func (c *CertContract) logAudit(operation, userID, orgID, details, txID string, blockHeight int) {
	if txID == "" {
		return
	}

	log := AuditLog{
		Operation:     operation,
		UserID:        userID,
		OrgID:         orgID,
		Details:       details,
		TransactionID: txID,
		BlockHeight:   blockHeight,
	}

	logBytes, err := json.Marshal(log)
	if err != nil {
		return

	}

	// 存储审计日志（键：操作类型+交易 ID）
	logKey := fmt.Sprintf("%s_%s", operation, txID)
	sdk.Instance.PutStateByte("audit_logs", logKey, logBytes)
}

func main() {
	if err := sandbox.Start(new(CertContract)); err != nil {
		fmt.Printf("合约启动失败: %v\n", err)
	}
}
