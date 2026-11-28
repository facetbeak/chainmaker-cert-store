<template>
  <section class="information-page" aria-labelledby="about-title">
    <h1 id="about-title">使用说明</h1>
    <p class="page-intro">系统包含查询机构、高校和教育主管部门三类账号，操作权限如下。</p>
    <div class="role-list">
      <article class="role-row">
        <h2>查询机构</h2>
        <p>按证书编号，或学生 ID 与姓名组合查询证书。两种查询方式选择其一。</p>
      </article>
      <article class="role-row">
        <h2>高校</h2>
        <p>录入学生和学历信息并颁发证书，也可查询证书内容和状态。</p>
      </article>
      <article class="role-row">
        <h2>教育主管部门</h2>
        <p>查询和颁发证书、查看全量台账，并在填写撤销原因后对证书执行撤销操作。</p>
      </article>
    </div>
    <p class="information-note">查询结果包含证书内容和当前状态。撤销证书时必须填写原因，已撤销的证书仍可查询，不能重复撤销。</p>
    <p class="information-note">登录后可在工作台查看用户信息。教育主管部门可从“撤销证书”填写证书编号及原因，也可在台账中选择证书后进入撤销表单。</p>
    <RouterLink class="text-link" to="/">返回首页 <span aria-hidden="true">→</span></RouterLink>
  </section>
</template>

