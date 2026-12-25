package com.protishruti.app.data

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.serialization.KSerializer
import kotlinx.serialization.builtins.ListSerializer

private val Context.dataStore by preferencesDataStore("protishruti")

/** Everything the app keeps: the accepted notice, a copy of the public fee table and topics, and the history list. */
class Store(context: Context) {
    private val data: DataStore<Preferences> = context.dataStore

    val noticeSeen: Flow<Boolean> = data.data.map { it[NOTICE] ?: false }.distinctUntilChanged()
    val legal: Flow<Legal?> = cached(LEGAL, Legal.serializer())
    val topics: Flow<Topics?> = cached(TOPICS, Topics.serializer())
    val questions: Flow<PublicQuestions?> = cached(QUESTIONS, PublicQuestions.serializer())
    val history: Flow<List<HistoryEntry>> = data.data.map { read(it) }.distinctUntilChanged()

    /** The version of the consent text the worker agreed to, or null. */
    val consent: Flow<String?> = data.data.map { it[CONSENT] }.distinctUntilChanged()
    suspend fun setConsent(version: String?) { data.edit { if (version == null) it.remove(CONSENT) else it[CONSENT] = version } }

    suspend fun acceptNotice() { data.edit { it[NOTICE] = true } }
    suspend fun saveLegal(json: String) = saveIfValid(LEGAL, Legal.serializer(), json)
    suspend fun saveTopics(json: String) = saveIfValid(TOPICS, Topics.serializer(), json)

    suspend fun saveQuestions(json: String) = saveIfValid(QUESTIONS, PublicQuestions.serializer(), json)

    suspend fun addHistory(entry: HistoryEntry) = editHistory { list -> (listOf(entry) + list.filter { it.id != entry.id }).take(100) }
    suspend fun deleteHistory(id: String) = editHistory { list -> list.filter { it.id != id } }
    suspend fun clearHistory() = editHistory { emptyList() }

    private suspend fun editHistory(change: (List<HistoryEntry>) -> List<HistoryEntry>) {
        data.edit { it[HISTORY] = ApiJson.encodeToString(LIST, change(read(it))) }
    }

    private fun read(p: Preferences): List<HistoryEntry> =
        p[HISTORY]?.let { runCatching { ApiJson.decodeFromString(LIST, it) }.getOrNull() }.orEmpty()

    private fun <T> cached(key: Preferences.Key<String>, type: KSerializer<T>): Flow<T?> =
        data.data.map { it[key] }.distinctUntilChanged().map { json ->
            json?.let { runCatching { ApiJson.decodeFromString(type, it) }.getOrNull() }
        }

    private suspend fun <T> saveIfValid(key: Preferences.Key<String>, type: KSerializer<T>, json: String) {
        Api.parse(type, json)
        data.edit { it[key] = json }
    }

    private companion object {
        val NOTICE = booleanPreferencesKey("notice_seen")
        val LEGAL = stringPreferencesKey("legal")
        val CONSENT = stringPreferencesKey("consent")
        val QUESTIONS = stringPreferencesKey("questions")
        val TOPICS = stringPreferencesKey("topics")
        val HISTORY = stringPreferencesKey("history")
        val LIST = ListSerializer(HistoryEntry.serializer())
    }
}
