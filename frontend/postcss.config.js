// PostCSS 配置 - Tailwind 4 通过 @tailwindcss/postcss 插件方式接入
// 注意：package.json "type": "module"，必须用 ESM 语法
export default {
  plugins: {
    '@tailwindcss/postcss': {},
    autoprefixer: {},
  },
};
