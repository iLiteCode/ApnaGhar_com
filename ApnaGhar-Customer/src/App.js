import React from "react";
import Layout from "./hocs/Layout";
import { BrowserRouter } from "react-router-dom";
import Routes from "./hocs/Routes";
import { Provider } from "react-redux";
import { store } from "./store/store";
import "slick-carousel/slick/slick.css";
import "slick-carousel/slick/slick-theme.css";
import { SearchProvider } from "./containers/SearchContext";
import { I18nProvider } from "./navfeatures/i18n";
import { ThemeProvider } from "./navfeatures/theme";
import DomTranslator from "./i18n/DomTranslator";
import { SiteProvider } from "./site/siteConfig";

function App() {
  return (
    <Provider store={store}>
      <SiteProvider>
      <ThemeProvider>
        <I18nProvider>
          <DomTranslator />
          <SearchProvider>
            <BrowserRouter>
              <Layout>
                <Routes />
              </Layout>
            </BrowserRouter>
          </SearchProvider>
        </I18nProvider>
      </ThemeProvider>
      </SiteProvider>
    </Provider>
  );
}

export default App;
