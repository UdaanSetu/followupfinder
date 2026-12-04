import jenkins.model.*
import com.cloudbees.plugins.credentials.*
import com.cloudbees.plugins.credentials.domains.*
import com.cloudbees.plugins.credentials.impl.*
import hudson.util.Secret

def domain = Domain.global()
def store = Jenkins.instance.getExtensionList('com.cloudbees.plugins.credentials.SystemCredentialsProvider')[0].getStore()

def newCred = new UsernamePasswordCredentialsImpl(
  CredentialsScope.GLOBAL,
  "github-followupfinder",
  "GitHub PAT for FollowupFinder",
  "UdaanSetu",
  "${GITHUB_TOKEN:?Set GITHUB_TOKEN env var}"
)

// Check if exists and update, or add
def existing = store.getCredentials(domain).find { it.id == newCred.id }
if (existing) {
    store.updateCredentials(domain, existing, newCred)
    println "Successfully updated credential github-followupfinder"
} else {
    store.addCredentials(domain, newCred)
    println "Successfully added credential github-followupfinder"
}
