package com.protishruti.app

import android.app.Application
import com.protishruti.app.data.Api
import com.protishruti.app.data.Content
import com.protishruti.app.data.Files
import com.protishruti.app.data.Store

class App : Application() {
    val api by lazy { Api(BuildConfig.BASE_URL) }
    val store by lazy { Store(this) }
    val files by lazy { Files(this) }
    val content by lazy { Content.load(this) }
}
